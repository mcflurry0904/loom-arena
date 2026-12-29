"""One serialized run. No retry or implicit reset of an actuator."""

import asyncio
from contextlib import AsyncExitStack
from datetime import UTC, datetime
from math import dist
from time import time
from uuid import uuid4

from ..config import ArenaConfig
from .attribution import attribute
from .gateway_client import GatewayClient, swipe_duration
from .metrics import evaluate
from .projection import Projection
from .schemas import (
    ActionRecord,
    Data,
    EvalReport,
    Exam,
    Level,
    Mode,
    Point,
    RawTouchEvent,
    Slot,
    Step,
)
from .sources.base import TouchSource
from .sources.puppet_web import Notify, PuppetPhone
from .sources.replay import ideal_plan, nominal_slot, replay_events
from .sources.virtual_stage import VirtualStage


def _position(p: Projection, norm: Point, edge: bool) -> Point:
    w, h = p.slot.screen_resolution
    xy = norm[0] * w, norm[1] * h
    if not edge:
        return xy
    # Move the requested extreme inward along a ray until all four margins are met.
    low, high = 0.0, 1.0
    for _ in range(24):
        t = (low + high) / 2
        u, v = xy[0] * (1 - t) + w * t / 2, xy[1] * (1 - t) + h * t / 2
        if p.mapper.is_inside_phone_safe_zone(p.slot.slot_id, *p.pixel_to_mm((u, v))):
            high = t
        else:
            low = t
    t = min(1.0, high + 0.008)
    return xy[0] * (1 - t) + w * t / 2, xy[1] * (1 - t) + h * t / 2


def _prepare(step: Step, slot: Slot, group: int, single: bool) -> ActionRecord:
    p = Projection(slot)
    start = _position(p, step.start, step.edge)
    a = p.pixel_to_mm(start)
    approach = None
    if step.direction:
        axis = step.direction[0]
        amount = -10 if step.direction[1] == "+" else 10
        approach = (a[0] + (amount if axis == "x" else 0), a[1] + (amount if axis == "y" else 0))
    elif step.module == "relay" and single:
        approach = p.pixel_to_mm(_position(p, (1 - step.start[0], 1 - step.start[1]), False))
    intent: Data = {"phone_id": slot.slot_id}
    targets = [a]
    if step.end:
        end = _position(p, step.end, step.edge)
        b = p.pixel_to_mm(end)
        if step.length_mm:
            k = step.length_mm / dist(a, b)
            b = a[0] + k * (b[0] - a[0]), a[1] + k * (b[1] - a[1])
            end = p.mm_to_pixel(b)
        targets.append(b)
        intent.update(
            type="swipe",
            start_px=start,
            end_px=end,
            duration_ms=swipe_duration(slot, start, end, step.duration_ms),
        )
    else:
        intent.update(type="tap", pixel_xy=start, dwell_ms=step.duration_ms)
    if approach:
        targets.append(approach)
    if not all(p.mapper.is_inside_phone_safe_zone(slot.slot_id, *pt) for pt in targets):
        raise ValueError("题目超出安全区，未派发")
    return ActionRecord(
        trace_id=uuid4().hex,
        module=step.module,
        label=step.label,
        group=group,
        direction=step.direction,
        burst=step.count > 1,
        interval_ms=step.interval_ms if step.count > 1 else 0,
        approach_mm=approach,
        l1_intent=intent,
        status="completed",
    )


def prepare(exam: Exam, slots: dict[str, Slot], primary: str) -> list[list[ActionRecord]]:
    if primary not in slots or not exam.steps:
        raise ValueError("请选择已挂载槽位与体能考卷")
    ids = [primary]
    todo = sorted(set(slots) - {primary})
    centers = {
        k: Projection(s).pixel_to_mm(_position(Projection(s), (0.5, 0.5), False))
        for k, s in slots.items()
    }
    while todo:
        ids.append(max(todo, key=lambda k: dist(centers[ids[-1]], centers[k])))
        todo.remove(ids[-1])
    return [
        [
            _prepare(
                step,
                slots[ids[i % len(ids)] if step.module == "relay" else primary],
                i + 1,
                len(ids) == 1,
            )
            for _ in range(step.count)
        ]
        for i, step in enumerate(exam.steps)
    ]


def _human_strokes(group: list[ActionRecord], events: list[RawTouchEvent]) -> None:
    # A double tap is one prompt but two independently measured contacts.
    index = -1
    batches: list[list[RawTouchEvent]] = [[] for _ in group]
    for e in events:
        if e.action == "down":
            index = min(index + 1, len(group) - 1)
        batches[max(0, index)].append(e)
    for action, batch in zip(group, batches, strict=True):
        attribute(action, batch)


async def _execute(
    g: GatewayClient, sources: list[TouchSource], p: Projection, group: list[ActionRecord]
) -> None:
    def connected() -> None:
        for source in sources:
            source.ensure_connected()

    for i, a in enumerate(group):
        if i:
            await asyncio.sleep(a.interval_ms / 1000)
        connected()
        if a.approach_mm:
            a.approach_receipt = await g.action(
                uuid4().hex, {"type": "move", "target_mm": a.approach_mm}
            )
            if a.approach_receipt["status"] != "completed":
                raise RuntimeError("预空移未完成，已中止")
            connected()
        a.options = {"profile": "human_default", "include_plan": True, "dry_run": False}
        receipt = await g.action(a.trace_id, a.l1_intent)
        a.status = receipt["status"]
        if a.status != "completed":
            a.error = receipt["error"]
            del group[i + 1 :]
            break
        a.plan_snapshot = receipt["plan_snapshot"]
        a.gcode_lines = receipt.get("gcode_lines", [])
        a.l3_execution = receipt["execution"]
        a.timing = receipt["timing"]
        plan = p.extract(a.plan_snapshot)
        if a.l1_intent["type"] == "swipe" and len(plan.l2_mm) < 2:
            raise ValueError("滑动回执缺少接触轨迹")
        group[i] = a.model_copy(update=plan.model_dump())
    # Wait once per group, otherwise the trailing packet guard distorts a burst.
    await asyncio.sleep(0.18)
    connected()
    for i, a in enumerate(group):
        if not a.timing:
            continue
        a.events = g.events.get(a.trace_id, [])
        start = a.approach_receipt.get("timing", a.timing)["accepted_at_ms"] - 120
        end = a.timing["finished_at_ms"] + 180
        if i + 1 < len(group) and group[i + 1].timing:
            end = min(end, (a.timing["finished_at_ms"] + group[i + 1].timing["accepted_at_ms"]) / 2)
        attribute(a, [e for source in sources for e in source.buffer.drain_window(start, end)])
    if g.alarms or g.warning:
        raise RuntimeError(g.warning or "网关报警，已中止")


async def run_exam(
    cfg: ArenaConfig,
    exam: Exam,
    mode: Mode,
    slot_id: str = "phone_01",
    *,
    phones: dict[str, PuppetPhone] | None = None,
    notify: Notify | None = None,
    replay_slots: dict[str, Slot] | None = None,
) -> EvalReport:
    phones = phones or {}
    environment: Data = {}
    level: Level = "probe_or_synthetic_ref"
    banner = "内部联调参考 · 合成回放，未连接硬件"
    actions: list[ActionRecord] = []
    relay = any(step.module == "relay" for step in exam.steps)
    async with AsyncExitStack() as stack:
        gateway = None
        sources: list[TouchSource] = []
        if mode in ("virtual_stage", "puppet_phone"):
            gateway = await stack.enter_async_context(GatewayClient(cfg))
            status, slots = await gateway.preflight(mode)
            environment.update(gateway=status, profile="human_default")
            if mode == "virtual_stage":
                stage = VirtualStage(cfg, slots)
                await stage.connect()
                stack.push_async_callback(stage.disconnect)
                sources.append(stage)
                level, banner = "virtual_stage", "虚拟闭环参考 · virtual-loom-3d，不能代替真机验收"
            else:
                level, banner = (
                    "production_live",
                    "实战级验收 · 实体网关与靶纸，须核对安装和屏幕映射",
                )
        elif mode == "human_mirror":
            slots = {key: phone.slot for key, phone in phones.items()}
            banner = "内部联调参考 · 人手同卷，L2 为引导轨迹，物理尺寸估算，无网关回执"
        else:
            slots = replay_slots or {slot_id: nominal_slot(slot_id)}
        groups = prepare(exam, slots, slot_id)
        if mode in ("human_mirror", "puppet_phone"):
            needed = set(slots) if relay else {slot_id}
            if not needed.issubset(phones):
                raise ConnectionError("请先连接所需槽位的靶纸")
            environment["clocks"] = {}
            for key in needed:
                phone = phones[key]
                phone.ensure_connected()
                phone.buffer.pending.clear()
                environment["clocks"][key] = phone.clock.model_dump()
                sources.append(phone)
        if relay and len(slots) == 1:
            environment["relay_warning"] = "单槽退化为同槽对角空移，无法检验跨槽串扰"
        start = time() * 1000
        for number, group in enumerate(groups, 1):
            first = group[0]
            key = first.l1_intent["phone_id"]
            slot = slots[key]
            p = Projection(slot)
            message: Data = {
                "type": "step_prompt",
                "exam": exam.title,
                "step": number,
                "total": len(groups),
                "mode": mode,
                "trace": first.trace_id,
                "label": first.label,
                "module": first.module,
                "intent": first.l1_intent,
                "screen": slot.screen_resolution,
                "direction": first.direction,
                "count": len(group),
            }
            if notify:
                await notify(message)
            target = phones[key] if mode in ("puppet_phone", "human_mirror") else None
            if target:
                await target.prompt(message)
            if gateway:
                await _execute(gateway, sources, p, group)
            else:
                for i, a in enumerate(group):
                    plan = ideal_plan(a.l1_intent, p)
                    group[i] = a.model_copy(update=plan.model_dump())
                    if mode == "offline_replay":
                        attribute(group[i], replay_events(group[i], start))
                        start += plan.contact_time_ms[-1] + (a.interval_ms or 300)
                if target:
                    _human_strokes(group, await target.collect(len(group)))
            actions.extend(group)
            if mode == "offline_replay" and not notify:
                continue
            result = await asyncio.to_thread(evaluate, group, slots)
            errors = [a.metrics.get("error_px") for a in group]
            feedback: Data = {
                "type": "step_feedback",
                "step": number,
                "total": len(groups),
                "trace": first.trace_id,
                "status": result.overall_status,
                "frechet_px": group[0].metrics.get("frechet_px"),
                "dwell_error_ms": group[0].metrics.get("dwell_error_ms"),
                "error_px": max((float(e) for e in errors if e is not None), default=None),
                "anomalies": [item for a in group for item in a.anomalies],
            }
            if target:
                target.trace = ""
                await target.send(feedback)
            if notify:
                await notify(feedback)
            if actions[-1].status != "completed":
                break
            if target or gateway:
                await asyncio.sleep(0.45 if target else 0.12)
        if mode == "virtual_stage":
            environment["fallback_timestamps"] = stage.fallback_count
    final = await asyncio.to_thread(evaluate, actions, slots)
    return EvalReport(
        **final.model_dump(),
        run_id="phys_" + uuid4().hex,
        mode=mode,
        slots=slots,
        created_at_iso=datetime.now(UTC).isoformat(),
        suite_name=exam.id,
        actions=actions,
        environment=environment,
        summary={"title": exam.title, "steps": len(groups), "actions": len(actions)},
        provenance=level,
        banner=banner,
    )
