"""按两套手机布局推算点中了什么。触控来自舞台，卡片和聊天含义来自布局。"""

import json
from functools import cache
from math import dist
from pathlib import Path
from typing import Any

from ..models import Box, Session, TouchStroke, UiEvent


@cache
def _layout() -> dict[str, Any]:
    # Defer loading until a scene is used so a missing build cannot prevent
    # FastAPI from starting and displaying the recovery instructions.
    path = Path(__file__).parents[1] / "web_dist" / "cloth" / "layout.json"
    if not path.is_file():
        path = Path(__file__).parents[3] / "frontend" / "public" / "cloth" / "layout.json"
    return dict(json.loads(path.read_text(encoding="utf8")))


def bbox(scene: str, target: str, w: int, h: int) -> Box:
    a, b, c, d = _layout()[scene][target]
    return a * w, b * h, c * w, d * h


def center(box: Box) -> tuple[float, float]:
    a, b, c, d = box
    return (a + c) / 2, (b + d) / 2


class VirtualSceneModel:
    def __init__(self, session: Session):
        self.session = session
        self.scene = session.scene if session.scene != "mixed" else "swipe_deck"
        self.index = self.photo = self.count = self.deletes = 0
        self.expanded = False
        self.shown = session.started_at_ms
        self.focus: float | None = None
        self.previous: tuple[float, tuple[float, float]] | None = None
        self.next_reply: float | None = None

    @property
    def card(self) -> dict[str, Any]:
        cards = _layout()["cards"]
        return dict(cards[self.index % len(cards)])

    def event(self, event_type: str, ts: float, **data: Any) -> UiEvent:
        return UiEvent(
            session_id=self.session.session_id, event_type=event_type, ts_ms=ts, payload=data
        )

    def show(self, ts: float) -> UiEvent:
        self.shown = ts
        if self.scene == "swipe_deck":
            c = self.card
            return self.event(
                "card.shown",
                ts,
                card_id=str(self.index),
                bio_length=len(c["bio"]),
                tag_count=len(c["tags"]),
                photo_count=c["photos"],
                complexity_score=c["complexity"],
            )
        replies = _layout()["replies"]
        reply = replies[self.index % len(replies)]
        self.incoming = len(reply)
        return self.event(
            "chat.msg_received",
            ts,
            msg_id=f"in{self.index}",
            char_count=len(reply),
            is_question=reply.endswith("？"),
        )

    def hit(self, t: TouchStroke) -> None:
        w, h = self.session.screen_w, self.session.screen_h
        x, y = t.points[0][:2]
        for target in _layout()[self.scene]:
            a, b, c, d = box = bbox(self.scene, target, w, h)
            if a <= x <= c and b <= y <= d:
                t.target_id = target
                t.target_bbox_px = box
                if t.kind == "tap" and target.startswith("key_"):
                    t.kind = "key_tap"
                break

    def handle(self, t: TouchStroke) -> list[UiEvent]:
        self.hit(t)
        if self.scene == "chat_dm":
            return self.chat(t)
        target = t.target_id or ""
        ts = t.end_ts_ms
        x, y = t.points[0][:2]
        w, h = self.session.screen_w, self.session.screen_h
        dx = t.points[-1][0] - x
        cid = str(self.index)
        if target == "card":
            last = next((p for p in reversed(t.points) if ts - p[2] >= 40), t.points[0])
            speed = abs(t.points[-1][0] - last[0]) / max(ts - last[2], 1)
            if t.kind == "swipe":
                if abs(dx) < 0.24 * w and speed <= 0.65 * (w / 390.0):
                    return [self.event("swipe.rebound", ts, card_id=cid, drag_distance_px=abs(dx))]
                decision = "like" if dx > 0 else "nope"
            elif y >= 0.62 * h:
                self.expanded = not self.expanded
                return [self.event("card.detail_toggle", ts, card_id=cid, expanded=self.expanded)]
            elif x < 0.45 * w or x > 0.55 * w:
                self.photo = (self.photo + (1 if x > w / 2 else -1)) % self.card["photos"]
                return [
                    self.event(
                        "card.photo_switch",
                        ts,
                        card_id=cid,
                        photo_index=self.photo,
                        direction="next" if x > w / 2 else "prev",
                    )
                ]
            else:
                return []
        elif target.startswith("btn_"):
            decision = target[4:]
        else:
            return []
        result = self.event(
            "swipe.decision",
            ts,
            card_id=cid,
            decision=decision,
            trigger="drag" if target == "card" else "button",
            dwell_before_decision_ms=max(0, ts - self.shown),
            card_complexity=self.card["complexity"],
        )
        self.index += 1
        self.photo = 0
        self.expanded = False
        return [result, self.show(ts)]

    def chat(self, t: TouchStroke) -> list[UiEvent]:
        events = []
        ts = t.end_ts_ms
        if not hasattr(self, "incoming"):
            events.append(self.show(self.shown))
        if self.next_reply is not None and self.next_reply <= t.start_ts_ms:
            self.index += 1
            events.append(self.show(self.next_reply))
            self.next_reply = None
        k = t.target_id or ""
        if t.kind == "swipe":
            events.append(
                self.event("chat.scroll", ts, delta_y_px=t.points[0][1] - t.points[-1][1])
            )
        elif k in ("btn_send", "key_enter"):
            if self.count and self.focus is not None:
                events.append(
                    self.event(
                        "chat.msg_sent",
                        ts,
                        msg_id=t.stroke_id,
                        char_count=self.count,
                        compose_duration_ms=ts - self.focus,
                        backspace_count=self.deletes,
                        reply_to_char_count=self.incoming,
                    )
                )
                self.next_reply = ts + 1200 + (self.index * 733) % 2601
                self.count = self.deletes = 0
                self.focus = self.previous = None
        elif k and t.target_bbox_px and k not in ("key_mode", "key_shift"):
            if self.focus is None:
                self.focus = t.start_ts_ms
                events.append(
                    self.event(
                        "chat.input_focus",
                        self.focus,
                        read_latency_ms=max(0, self.focus - self.shown),
                    )
                )
            if k != "input":
                xy = center(t.target_bbox_px)
                back = k == "key_backspace"
                self.deletes += int(back)
                added = len(_layout()["quick"][int(k[-1]) - 1]) if k.startswith("quick_") else 1
                self.count = max(0, self.count + (-1 if back else added))
                events.append(
                    self.event(
                        "chat.key_press",
                        ts,
                        key=k.removeprefix("key_"),
                        is_backspace=back,
                        key_center_px=xy,
                        hold_ms=t.duration_ms,
                        flight_ms=t.start_ts_ms - self.previous[0] if self.previous else None,
                        prev_key_dist_px=dist(xy, self.previous[1]) if self.previous else None,
                        target_bbox_px=t.target_bbox_px,
                    )
                )
                self.previous = ts, xy
        return events
