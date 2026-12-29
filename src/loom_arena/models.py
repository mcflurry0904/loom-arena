"""手机、舞台和评分报告共用的数据格式。时间戳统一用从 Unix 纪元起算的毫秒数。"""

import json
import time
from typing import Annotated, Any, Literal, Self
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator, model_validator

Id = Annotated[str, Field(min_length=1, max_length=128)]
Scene = Literal["swipe_deck", "chat_dm", "mixed"]
Source = Literal["recorded_human", "synthetic_reference", "gateway_probe", "sim_probe"]
Provenance = Literal["production_live", "virtual_stage", "probe_or_synthetic_ref"]
Box = tuple[float, float, float, float]
Point = tuple[float, float, float, float | None, float | None, float | None]
Status = Literal["ok", "insufficient_data", "not_applicable"]


def now_ms() -> float:
    return time.time_ns() / 1e6


def uid(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, populate_by_name=True)

    @field_validator("payload", "metadata", check_fields=False)
    @classmethod
    def json_safe(cls, data: dict[str, Any]) -> dict[str, Any]:
        json.dumps(data, allow_nan=False)
        return data


class Run(Model):
    run_id: Id = Field(default_factory=lambda: uid("run"))
    name: Id
    role: Literal["human_baseline", "loom_candidate"]
    baseline_source: Source
    strategy_name: str | None = None
    created_at_ms: float = Field(default_factory=now_ms)
    metadata: dict[str, Any] = {}

    @model_validator(mode="after")
    def check_source(self) -> Self:
        if self.role == "human_baseline" and self.baseline_source not in (
            "synthetic_reference",
            "recorded_human",
        ):
            raise ValueError("Invalid baseline source")
        if self.baseline_source == "recorded_human" and self.role != "human_baseline":
            raise ValueError("Recorded human data must be a baseline")
        return self


class Session(Model):
    session_id: Id = Field(default_factory=lambda: uid("ses"))
    run_id: Id
    slot_id: Id
    account_id: Id
    scene: Scene
    device_kind: Literal["real_phone", "emulator", "virtual_stage", "sim_local"] = "real_phone"
    screen_w: PositiveInt = 1080
    screen_h: PositiveInt = 2400
    slot_pos_mm: tuple[float, float] | None = None
    started_at_ms: float = Field(default_factory=now_ms)
    ended_at_ms: float | None = None
    metadata: dict[str, Any] = {}


class TouchPoint(Model):
    session_id: Id
    pointer_id: int = 1
    action: Literal["down", "move", "up", "cancel"]
    x_px: float
    y_px: float
    ts_ms: float
    touch_major: float | None = None
    touch_minor: float | None = None
    pressure: float | None = None
    target_id: str | None = None
    target_bbox_px: Box | None = None

    def compact(self) -> Point:
        return self.x_px, self.y_px, self.ts_ms, self.touch_major, self.touch_minor, self.pressure


class TouchStroke(Model):
    stroke_id: Id = Field(default_factory=lambda: uid("stk"))
    session_id: Id
    kind: Literal["swipe", "tap", "key_tap"]
    points: list[Point] = Field(min_length=2)
    target_id: str | None = None
    target_bbox_px: Box | None = None

    @model_validator(mode="after")
    def check_times(self) -> Self:
        if any(b[2] < a[2] for a, b in zip(self.points, self.points[1:])):
            raise ValueError("Unordered stroke")
        return self

    @property
    def start_ts_ms(self) -> float:
        return self.points[0][2]

    @property
    def end_ts_ms(self) -> float:
        return self.points[-1][2]

    @property
    def duration_ms(self) -> float:
        return self.end_ts_ms - self.start_ts_ms

    @property
    def has_native_ellipse(self) -> bool:
        return any(p[3] is not None and p[4] is not None for p in self.points)


class UiEvent(Model):
    schema_version: Literal["arena.event.v1"] = Field(default="arena.event.v1", alias="schema")
    event_id: Id = Field(default_factory=lambda: uid("evt"))
    session_id: Id
    event_type: Id
    ts_ms: float
    payload: dict[str, Any] = {}


class Batch(Model):
    touch_points: list[TouchPoint] = []
    strokes: list[TouchStroke] = []
    ui_events: list[UiEvent] = []


class LayerResult(Model):
    status: Status = "insufficient_data"
    score: float | None = Field(default=None, ge=0, le=100)
    metrics: dict[str, Any] = {}
    risks: dict[str, float] = {}


class Drift(Model):
    baseline: float
    candidate: float
    ks_d: float
    ks_p: float
    wasserstein_norm: float
    score: float


class TuningHint(Model):
    target_repo: str
    parameter: str
    finding: str
    recommendation: str
    contribution: float


class ArenaReport(Model):
    version: str = "0.1.0"
    # Historical snapshots carry no independent evidence of the recording channel.
    provenance: Provenance = "probe_or_synthetic_ref"
    banner: str = "内部联调参考 · 历史快照缺少采集链证据，请重新分析原始记录"
    health: dict[str, Any] = {}
    exam_id: str = ""
    created_at_ms: float = Field(default_factory=now_ms)
    baseline: Run
    candidate: Run
    baseline_source: Source
    counts: dict[str, int]
    layers: dict[str, LayerResult]
    weights: dict[str, float]
    drift: dict[str, Drift]
    attribution: dict[str, float] = {}
    hints: list[TuningHint]
    total_score: float | None
    verdict: Literal["PASS", "WARN", "HIGH_RISK", "insufficient_data"]
    charts: dict[str, Any]
