"""Self-contained audit record with evidence for each cell of the matrix."""

import json
from html import escape
from pathlib import Path

from .models import AuditReport


def audit_html(report: AuditReport) -> str:
    matrix = report.matrix
    rows = []
    for case in report.cases:
        passed = case.verdict in ("HIGH_RISK", "FAIL") if case.fault else case.verdict == "PASS"
        rows.append(
            f"<tr><td>{escape(case.name)}</td><td>{'故障' if case.fault else '正常'}</td>"
            f'<td class="{"ok" if passed else "bad"}">{escape(case.verdict)}</td>'
            f"<td><details><summary>实测证据</summary><pre>{escape(json.dumps(case.evidence, ensure_ascii=False, indent=2))}</pre></details></td></tr>"
        )
    notes = "".join(f"<li>{escape(note)}</li>" for note in report.notes)
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>考官自检</title>
<style>body{{max-width:980px;margin:3% auto;padding:16px;background:#FFFFFF;color:#111827;font:15px/1.7 system-ui;font-variant-numeric:tabular-nums}}
th,aside{{background:#F7F8FA}}aside{{border-left:4px solid #2563eb;padding:12px}}
table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;padding:9px;border-bottom:1px solid #E5E7EB}}
.ok{{color:#08764e}}.bad{{color:#b42318}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}summary{{cursor:pointer}}</style>
<main><h1>考官自检 · {escape(report.verdict)}</h1><aside><b>评测溯源诚实横幅</b>　{escape(report.banner)}<br>留出来源　{escape(report.holdout_source)}</aside>
<h2>捕获 {matrix["tp"]}/8　误报 {matrix["fp"]}/2</h2>
<table><tr><th>真实类别</th><th>触发告警</th><th>通过或漏检</th><th>待复核</th></tr>
<tr><td>故障</td><td>{matrix["tp"]}</td><td>{matrix["fn"]}</td><td>计入漏检</td></tr>
<tr><td>正常</td><td>{matrix["fp"]}</td><td>{matrix["tn"]}</td><td>{matrix["inconclusive"]}</td></tr></table>
<ul>{notes}</ul><table><tr><th>样本</th><th>真值</th><th>判定</th><th>依据</th></tr>{"".join(rows)}</table></main></html>"""


def write_audit(report: AuditReport, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "self_audit.json").write_text(report.model_dump_json(indent=2), encoding="utf8")
    path = directory / "self_audit.html"
    path.write_text(audit_html(report), encoding="utf8")
    return path
