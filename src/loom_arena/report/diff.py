from dataclasses import dataclass
from pathlib import Path

from ..models import ArenaReport
from .html_writer import document, legend, metrics, recommendations, safe, score, source, table
from .svg_charts import LABELS, charts


@dataclass
class Change:
    name: str
    old: float | None
    new: float | None

    @property
    def delta(self) -> float | None:
        return None if self.old is None or self.new is None else self.new - self.old

    @property
    def status(self) -> str:
        if self.delta is None:
            return "N/A"
        if self.delta <= -3:
            return "IMPROVED"
        return "REGRESSED" if self.delta >= 3 else "UNCHANGED"

    def row(self) -> tuple[str, ...]:
        return (
            self.name,
            score(self.old),
            score(self.new),
            "N/A" if self.delta is None else f"{self.delta:+.2f}",
            self.status,
        )


def changes(old: ArenaReport, new: ArenaReport) -> list[Change]:
    return [
        Change("总分", old.total_score, new.total_score),
        *[Change(label, old.layers[k].score, new.layers[k].score) for k, label in LABELS.items()],
    ]


def raw_changes(
    old: ArenaReport, new: ArenaReport, key: str
) -> list[tuple[str, float, float, float]]:
    a, b = metrics(old, key), metrics(new, key)
    return [
        (k, v, b[k], b[k] - v)
        for k, v in a.items()
        if type(v) in (float, int) and type(b.get(k)) in (float, int)
    ]


def write_diff(old: ArenaReport, new: ArenaReport, path: Path) -> None:
    comparison = changes(old, new)
    status = comparison[0].status
    figures = charts(new, old)
    a, b = old.candidate.name, new.candidate.name
    body = f"""<header><div><small>Loom Arena　/　实验对比</small>
    <h1>{safe(a)} → {safe(b)}</h1></div><em class="{status}">{status}</em></header>"""
    body += source(new)
    if old.baseline.run_id != new.baseline.run_id:
        body += source(old) + '<div class="notice">两次实验使用不同基线，请谨慎解读分差。</div>'
    body += legend(a, b) + table(
        ["风险", "原值", "新值", "变化", "判定"], [c.row() for c in comparison]
    )
    body += "<figure>" + figures[0] + "</figure>"
    for i, (key, name) in enumerate(LABELS.items()):
        body += f"<h2>{name}</h2>"
        for f in ((1, 2), (3,), (4,), ())[i]:
            body += "<figure>" + figures[f] + "</figure>"
        body += table(["实测指标", "原值", "新值", "变化"], raw_changes(old, new, key))
    document("Loom Arena · 对比", body + recommendations(new), path)
