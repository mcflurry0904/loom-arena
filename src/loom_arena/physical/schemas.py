from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, NonNegativeFloat, PositiveInt, model_validator

Point = tuple[float, float]
Data = dict[str, Any]
Verdict = Literal["PASS", "WARN", "FAIL"]


class Model(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)


class Slot(Model):
    slot_id: str
    model_name: str | None = None
    screen_resolution: tuple[PositiveInt, PositiveInt]
    calibration_points: dict[str, list[Point]]
    safe_margin_mm: NonNegativeFloat = 0


class ClockSyncResult(Model):
    offset_ms: float = 0
    rtt_median_ms: float = 0
    rounds: int = 0


class RawTouchEvent(Model):
    slot_id: str
    action: Literal["down", "move", "up", "cancel"]
    x_px: float
    y_px: float
    t_client_ms: float
    t_host_ms: float
    pointer_id: int = 0
    touch_major: float | None = None
    touch_minor: float | None = None
    pressure: float | None = None
    source: Literal["virtual_stage", "puppet_phone", "web_target", "native_bridge", "replay"]

    @property
    def point(self) -> Point:
        return self.x_px, self.y_px


class TouchStroke(Model):
    events: list[RawTouchEvent]

    @property
    def duration(self) -> float:
        return self.events[-1].t_host_ms - self.events[0].t_host_ms


class Plan(Model):
    l2_projected_px: list[Point] = []
    l2_mm: list[Point] = []
    l2_time_ms: list[float] = []
    dwell_ms: float = 0
    contact_mm: list[Point] = []
    contact_time_ms: list[float] = []
    speed_mm_s: list[float] = []


class GatewayReceipt(Model):
    trace_id: str
    status: Literal["completed"]
    timing: Data = {}
    execution: Data = {}
    plan_snapshot: Data
    gcode_lines: list[str] = []


class ActionRecord(Plan):
    direction: str = ""
    group: int = 0
    phantom_count: int = 0
    approach_mm: Point | None = None
    approach_receipt: Data = {}
    interval_ms: float = 0
    trace_id: str
    module: str
    label: str
    burst: bool = False
    l1_intent: Data
    options: Data = {}
    status: Literal["completed", "rejected", "error"]
    plan_snapshot: Data = {}
    gcode_lines: list[str] = []
    l3_execution: Data = {}
    timing: Data = {}
    events: list[Data] = []
    error: Data = {}
    l4_strokes: list[TouchStroke] = []
    orphans: list[RawTouchEvent] = []
    anomalies: list[str] = []
    metrics: Data = {}

    @property
    def main(self) -> TouchStroke | None:
        return max(self.l4_strokes, key=lambda s: (len(s.events), s.duration), default=None)


class Check(Model):
    module: str
    metric: str
    value: float | None
    threshold: str
    unit: str
    status: Literal["PASS", "FAIL", "N/A"]


class Evaluation(Model):
    patch_yaml: str = ""
    overall_status: Verdict = "PASS"
    checks: list[Check] = []
    modules: dict[str, Data] = {}
    recommendations: list[str] = []


Mode = Literal["virtual_stage", "puppet_phone", "human_mirror", "offline_replay"]
Level = Literal["production_live", "virtual_stage", "probe_or_synthetic_ref"]


class MirrorComparison(Model):
    machine_id: str
    human_id: str
    metrics: dict[str, Data]
    notes: list[str] = []


class EvalReport(Evaluation):
    mode: Mode
    slots: dict[str, Slot]
    provenance: Level
    banner: str
    mirror: MirrorComparison | None = None
    schema_version: Literal["1.0"] = "1.0"
    run_id: str
    created_at_iso: str
    environment: Data
    suite_name: str
    summary: Data
    actions: list[ActionRecord]


class Change(Model):
    module: str
    metric: str
    old: float | None
    new: float | None
    delta: float | None
    trend: str


class PhysicalDiff(Model):
    before: str
    after: str
    changes: list[Change]
    banner: str


Ratio = Annotated[float, Field(ge=0, le=1)]
Norm = tuple[Ratio, Ratio]


class Step(Model, extra="forbid"):
    label: str = Field(min_length=1)
    module: Literal["grid_accuracy", "swipe_fidelity", "timing_solenoid", "backlash", "relay"]
    start: Norm
    end: Norm | None = None
    duration_ms: int = Field(default=85, ge=30, le=1500)
    count: int = Field(default=1, ge=1, le=12)
    interval_ms: int = Field(default=180, ge=130, le=2000)
    direction: Literal["", "x+", "x-", "y+", "y-"] = ""
    length_mm: float | None = Field(default=None, ge=10, le=200)
    edge: bool = False

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if (self.module == "backlash") != bool(self.direction):
            raise ValueError("背隙题需要明确趋近方向")
        if self.end is None:
            if self.module == "swipe_fidelity" or self.length_mm or self.duration_ms > 500:
                raise ValueError("检查滑动终点或按压时长")
        elif (
            self.start == self.end
            or self.count > 1
            or self.module not in {"swipe_fidelity", "relay"}
        ):
            raise ValueError("滑动必须有两个不同的端点且单次执行")
        return self


class Exam(Model, extra="forbid"):
    id: str = Field(pattern=r"^[a-z][a-z_]+$")
    title: str = Field(min_length=2)
    purpose: str = Field(min_length=4)
    difficulty: Literal["基础", "进阶", "专项"]
    scenarios: list[str] = Field(min_length=1)
    seconds: PositiveInt
    kind: Literal["physical", "behavioral"]
    steps: list[Step] = []
    focus: list[str] = []

    @model_validator(mode="after")
    def complete(self) -> Self:
        if (self.kind == "physical") != bool(self.steps) or bool(self.focus) == bool(self.steps):
            raise ValueError("体能卷需要动作，行为卷需要审查维度")
        return self
