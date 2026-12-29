"""Archive independent snapshots together without constructing a fictitious combined score."""

from datetime import datetime
from pathlib import Path

from ..exams.models import AuditReport
from ..models import ArenaReport
from ..physical.report._page import METRICS
from ..physical.schemas import EvalReport
from .html_writer import document, safe, score, table
from .svg_charts import LABELS


def _stamp(ms: float) -> str:
    return datetime.fromtimestamp(ms / 1000).astimezone().isoformat(timespec="seconds")


def _heading(name: str, verdict: str, banner: str, when: str) -> str:
    color = {"HIGH_RISK": "HIGH_RISK", "FAIL": "HIGH_RISK", "PASS": "PASS"}.get(verdict, "WARN")
    return (
        f'<h2>{safe(name)}　<em class="{color}">{safe(verdict)}</em></h2>'
        f"<p>{safe(when)}</p><article>{safe(banner)}</article>"
    )


def joint_html(
    physical: EvalReport | None, behavior: ArenaReport | None, audit: AuditReport | None
) -> str:
    items = [
        "<header><h1>综合联考总成绩单</h1><small>Loom 统一考场</small></header>",
        (
            '<div class="notice"><strong>评测溯源诚实横幅</strong>　各取最近一次结果。请先核对时间与来源，'
            "三场可能来自不同设备与配置。虚拟闭环、合成回放和内部联调结果不能证明实战达标。</div>"
        ),
    ]
    if physical:
        p = physical
        items.extend(
            [
                _heading("机器体能", p.overall_status, p.banner, p.created_at_iso),
                f"<h3>{safe(p.summary['title'])} · {len(p.actions)} 次动作</h3>",
                table(
                    ["项目", "实测", "单位", "门槛", "判定"],
                    [
                        (METRICS.get(c.metric, c.metric), c.value, c.unit, c.threshold, c.status)
                        for c in p.checks
                    ],
                ),
                "<p>下发规划相对意图的偏移只供观察。门禁依据触控与规划的执行偏差。</p>",
                *[f"<p>{safe(r)}</p>" for r in p.recommendations],
                f"<code>{safe(p.run_id)}</code>",
            ]
        )
    else:
        items.append(
            "<h2>机器体能 · 待考</h2><p>请在体能考场完成一份机器卷。人手挑战单独保存。</p>"
        )
    if behavior:
        b = behavior
        items.extend(
            [
                _heading("仿人行为", b.verdict, b.banner, _stamp(b.created_at_ms)),
                f"<h3>{safe(b.candidate.name)}　风险分 {score(b.total_score)}</h3>",
                f"<p>参考卷　{safe(b.baseline.name)} · {safe(b.baseline_source)}</p>",
                table(
                    ["评分层", "状态", "风险分", "实际权重"],
                    [
                        (
                            label,
                            b.layers[k].status,
                            score(b.layers[k].score),
                            f"{b.weights.get(k, 0):.1%}",
                        )
                        for k, label in LABELS.items()
                    ],
                ),
                f"<p>标准卷有效滑动　{safe(b.health.get('valid_swipes', '未知'))} / 20</p>",
                *[
                    f"<p>{safe(gap)}</p>"
                    for gap in b.health.get("gaps", ["旧快照缺少样本统计，请重新分析。"])
                ],
                f"<p>补录入口　{safe(b.health.get('refill_url', '/mobile'))}</p>",
                f"<code>{safe(b.candidate.run_id)} / {safe(b.baseline.run_id)}</code>",
            ]
        )
    else:
        items.append(
            "<h2>仿人行为 · 待考</h2><p>请在仿人考试中选择真人标准卷，旁路录制后阅卷。</p>"
        )
    if audit:
        m = audit.matrix
        items.extend(
            [
                _heading("考官自检", audit.verdict, audit.banner, _stamp(audit.created_at_ms)),
                f"<h3>捕获 {m['tp']}/8　误报 {m['fp']}/2　正常通过 {m['tn']}/2</h3>",
                f"<p>留出来源　{safe(audit.holdout_source)}</p>",
                table(
                    ["盲测样本", "真值", "判定"],
                    [(c.name, "故障" if c.fault else "正常", c.verdict) for c in audit.cases],
                ),
                *[f"<p>{safe(note)}</p>" for note in audit.notes],
                f"<code>{safe(audit.run_id)}</code>",
            ]
        )
    else:
        items.append("<h2>考官自检 · 待考</h2><p>请先运行本地考官自检。</p>")
    return document(
        "综合联考总成绩单", "".join(items), footer="独立快照汇总 · 结果仅适用于本次记录"
    )


def write_joint(
    directory: Path,
    physical: EvalReport | None,
    behavior: ArenaReport | None,
    audit: AuditReport | None,
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "joint_scorecard.html"
    path.write_text(joint_html(physical, behavior, audit), encoding="utf8")
    return path
