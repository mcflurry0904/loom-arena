import asyncio
from math import dist
from typing import ClassVar

import pytest
from pydantic import ValidationError

from loom_arena.config import load_config
from loom_arena.physical import runner
from loom_arena.physical.attribution import EventBuffer
from loom_arena.physical.projection import Projection
from loom_arena.physical.schemas import ClockSyncResult, Exam, Step
from loom_arena.physical.sources.puppet_web import PuppetPhone
from loom_arena.physical.sources.replay import ideal_plan, nominal_slot, replay_events

SLOT = nominal_slot()
TAP = Step(module="grid_accuracy", label="点击", start=(0.5, 0.5))
BURST = Step(module="timing_solenoid", label="连点", start=(0.5, 0.5), count=2)
RELAY = Step(module="relay", label="接力", start=(0.2, 0.2))
SWIPE = Step(module="swipe_fidelity", label="拂动", start=(0.25, 0.4), end=(0.9, 0.4), length_mm=14)


def exam(*steps):
    return Exam(
        id="unit",
        title="体测",
        purpose="检查回放",
        difficulty="基础",
        scenarios=["test"],
        seconds=3,
        kind="physical",
        steps=steps,
    )


def test_invalid_paper():
    for change in [{"direction": "x-"}, {"module": "swipe_fidelity"}, {"end": (0.7, 0.2)}]:
        with pytest.raises(ValidationError):
            Step.model_validate({**TAP.model_dump(), **change})
    with pytest.raises(ValidationError):
        exam()
    with pytest.raises(ValueError):
        runner.prepare(exam(TAP), {}, "none")
    with pytest.raises(ValueError, match="安全区"):
        runner.prepare(
            exam(TAP.model_copy(update={"start": (0, 0)})), {SLOT.slot_id: SLOT}, SLOT.slot_id
        )


async def test_replay():
    edge = TAP.model_copy(update={"start": (0, 0), "edge": True})
    backlash = Step(module="backlash", label="回程", direction="y-", start=(0.5, 0.6))
    r = await runner.run_exam(load_config(), exam(edge, backlash, SWIPE, RELAY), "offline_replay")
    assert r.environment["relay_warning"] and r.actions[1].approach_mm
    assert dist(*r.actions[2].l2_mm[::80]) == pytest.approx(14)
    assert r.actions[0].l2_mm[0][0] > 2
    from loom_arena.physical.sources.replay import replay_saved

    r.actions[0].l4_strokes.clear()
    repeated = replay_saved(r)
    assert repeated.overall_status == "FAIL" and repeated.actions[0].anomalies == ["missed"]
    assert not r.actions[0].anomalies
    slots = {k: nominal_slot(k) for k in ("phone_01", "two", "three")}
    r = await runner.run_exam(
        load_config(), exam(RELAY, RELAY, RELAY), "offline_replay", replay_slots=slots
    )
    assert {a.l1_intent["phone_id"] for a in r.actions} == set(slots)


def simulated(action, t=1000):
    plan = ideal_plan(action.l1_intent, Projection(SLOT))
    return replay_events(action.model_copy(update=plan.model_dump()), t)


async def test_phone():
    prompts = []

    async def send(msg):
        prompts.append(msg)
        if msg["type"] == "step_prompt":
            a = runner.prepare(exam(BURST), {SLOT.slot_id: SLOT}, SLOT.slot_id)[0][0]
            phone.ingest(msg["trace"], simulated(a) + simulated(a, 1230))

    phone = PuppetPhone(SLOT, ClockSyncResult(rounds=5), send)
    report = await runner.run_exam(
        load_config(),
        exam(BURST),
        "human_mirror",
        phones={SLOT.slot_id: phone},
        notify=lambda m: asyncio.sleep(0),
    )
    assert len(report.actions) == 2 and all(len(a.l4_strokes) == 1 for a in report.actions)
    assert [p["type"] for p in prompts] == ["step_prompt", "step_feedback"]
    assert report.provenance == "probe_or_synthetic_ref"
    phone.trace = "new"
    with pytest.raises(ValueError):
        phone.ingest("old", [])
    events = simulated(report.actions[0])
    with pytest.raises(ValueError):
        phone.ingest("new", [events[0]] * 5001)
    with pytest.raises(ValueError):
        phone.ingest("new", [events[0].model_copy(update={"slot_id": "other"})])
    phone._ended = 0
    task = asyncio.create_task(phone.collect(1))
    await asyncio.sleep(0)
    phone.close()
    with pytest.raises(ConnectionError):
        await task


class FakeGateway:
    warning = ""
    alarms: ClassVar = []
    events: ClassVar = {}
    reject = ""
    clock = 1000

    def __init__(self, cfg):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def preflight(self, mode):
        return {"state": "idle"}, {SLOT.slot_id: SLOT}

    async def action(self, trace, intent):
        if intent["type"] == self.reject:
            return {"status": "rejected", "error": {"http_status": 422}}
        self.clock += 350
        if intent["type"] == "tap":
            a = runner.prepare(exam(TAP), {SLOT.slot_id: SLOT}, SLOT.slot_id)[0][0]
            for e in simulated(a, self.clock):
                FakeStage.buffer.push(e)
        return {
            "status": "completed",
            "timing": {"accepted_at_ms": self.clock, "finished_at_ms": self.clock + 100},
            "plan_snapshot": {
                "segments": [
                    {"kind": "rapid", "target_xy_mm": [36, 80]},
                    {"kind": "z_down"},
                    {"kind": "dwell", "duration_ms": 85},
                    {"kind": "z_up"},
                ]
            },
            "execution": {"z_is_down": False},
        }


class FakeStage:
    fallback_count = 0
    buffer = EventBuffer()

    def __init__(self, cfg, slots):
        FakeStage.buffer = EventBuffer()

    def ensure_connected(self):
        pass

    async def connect(self):
        pass

    async def disconnect(self):
        pass


async def test_live_paths(monkeypatch):
    monkeypatch.setattr(runner, "GatewayClient", FakeGateway)
    monkeypatch.setattr(runner, "VirtualStage", FakeStage)
    cfg = load_config()
    r = await runner.run_exam(cfg, exam(BURST), "virtual_stage")
    assert r.provenance == "virtual_stage" and all(a.main for a in r.actions)
    with pytest.raises(ConnectionError):
        await runner.run_exam(cfg, exam(TAP), "puppet_phone")
    phone = PuppetPhone(SLOT, ClockSyncResult(rounds=5), lambda m: asyncio.sleep(0))
    r = await runner.run_exam(cfg, exam(RELAY), "puppet_phone", phones={SLOT.slot_id: phone})
    assert "missed" in r.actions[0].anomalies and r.actions[0].approach_receipt
    monkeypatch.setattr(FakeGateway, "reject", "move")
    with pytest.raises(RuntimeError):
        await runner.run_exam(cfg, exam(RELAY), "virtual_stage")
    monkeypatch.setattr(FakeGateway, "reject", "tap")
    r = await runner.run_exam(cfg, exam(TAP, BURST), "virtual_stage")
    assert len(r.actions) == 1 and r.actions[0].error and r.overall_status == "FAIL"
    monkeypatch.setattr(FakeGateway, "alarms", [{}])
    with pytest.raises(RuntimeError):
        await runner.run_exam(cfg, exam(TAP), "virtual_stage")
