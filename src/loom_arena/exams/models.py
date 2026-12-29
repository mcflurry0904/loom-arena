"""Count outcomes only after both measurement engines have finished."""

from typing import Any, Literal, Self

from pydantic import Field, model_validator

from ..config import ArenaConfig
from ..models import Model, now_ms, uid


def risk_verdict(score: float | None, cfg: ArenaConfig) -> str:
    limits = cfg.analysis.verdict_thresholds
    if score is None:
        return "insufficient_data"
    if score <= limits.pass_max_score:
        return "PASS"
    return "WARN" if score <= limits.warn_max_score else "HIGH_RISK"


class AuditCase(Model):
    name: str
    family: Literal["physical", "behavioral"]
    fault: bool
    verdict: str
    evidence: dict[str, Any]


class AuditReport(Model):
    run_id: str = Field(default_factory=lambda: uid("audit"))
    created_at_ms: float = Field(default_factory=now_ms)
    cases: list[AuditCase]
    holdout_source: str
    notes: list[str]
    provenance: Literal["probe_or_synthetic_ref"] = "probe_or_synthetic_ref"
    banner: str = "内部联调参考 · 故障注入与留出检验，仅验证考官"
    matrix: dict[str, int] = Field(default_factory=dict)
    verdict: str = ""

    @model_validator(mode="after")
    def summarize(self) -> Self:
        faults = [c for c in self.cases if c.fault]
        normal = [c for c in self.cases if not c.fault]
        if len(faults) != 8 or len(normal) != 2 or len({c.name for c in self.cases}) != 10:
            raise ValueError("盲测需要 8 类独立故障和 2 类对照")
        tp = sum(c.verdict in {"FAIL", "HIGH_RISK"} for c in faults)
        tn = sum(c.verdict == "PASS" for c in normal)
        fp = sum(c.verdict in {"FAIL", "HIGH_RISK"} for c in normal)
        self.matrix = {"tp": tp, "fn": 8 - tp, "tn": tn, "fp": fp, "inconclusive": 2 - tn - fp}
        self.verdict = "PASS" if tp == 8 and tn == 2 else "FAIL"
        return self
