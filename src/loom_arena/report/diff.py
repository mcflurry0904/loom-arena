from dataclasses import dataclass
from pathlib import Path

from ..models import ArenaReport
from .html_writer import (
    display_name,
    document,
    legend,
    metrics,
    recommendations,
    safe,
    save,
    score,
    source,
    table,
)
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


def diff_html(old: ArenaReport, new: ArenaReport) -> str:
    comparison = changes(old, new)
    status = comparison[0].status
    labels = {
        "IMPROVED": "风险下降",
        "REGRESSED": "风险上升",
        "UNCHANGED": "变化不到 3 分",
        "N/A": "无法比较",
    }
    figures = charts(new, old)
    a, b = display_name(old.candidate), display_name(new.candidate)
    body = f"""<header><div><small>Loom Arena　/　前后对比</small>
    <h1>{safe(a)} → {safe(b)}</h1></div><em class="{status}">{labels[status]}</em></header><p>变化按后一次减前一次计算，负数表示风险降低。相差至少 3 分才标记为上升或下降。</p><p>对照卷　{safe(display_name(new.baseline))}</p>"""
    body += source(old, "前次 · ") + source(new, "本次 · ")
    if old.baseline.run_id != new.baseline.run_id:
        body += '<div class="notice">两次考试用了不同参考卷，请谨慎解读分差。</div>'
    if old.provenance != new.provenance or old.weights != new.weights:
        body += '<div class="notice">采集条件或计分权重发生变化，请核对溯源与缺项后再比较。</div>'
    body += legend(a, b) + table(
        ["风险", "原值", "新值", "变化", "判定"],
        [(*c.row()[:-1], labels[c.status]) for c in comparison],
    )
    body += "<figure>" + figures[0] + "</figure>"
    for i, (key, name) in enumerate(LABELS.items()):
        body += f"<h2>{name}</h2>"
        for f in ((1, 2), (3,), (4,), ())[i]:
            body += "<figure>" + figures[f] + "</figure>"
        body += (
            "<details><summary>专业明细</summary>"
            + table(["实测指标", "原值", "新值", "变化"], raw_changes(old, new, key))
            + "</details>"
        )
    return document(
        "Loom Arena · 对比",
        body
        + recommendations(new)
        + f"<details><summary>判定代码</summary>{status} · {old.baseline_source} / {new.baseline_source}</details>",
    )


def write_diff(old: ArenaReport, new: ArenaReport, path: Path) -> None:
    save(diff_html(old, new), path)
