import re
from xml.etree import ElementTree

from loom_arena.config import load_config
from loom_arena.engine.analyzer import analyze
from loom_arena.engine.baseline import synthetic_reference
from loom_arena.models import Run
from loom_arena.report.diff import diff_html
from loom_arena.report.html_writer import classroom, document, report_html, source
from loom_arena.storage import SessionStore


def test_classroom_math_and_diagrams():
    html = classroom()
    assert "default-src 'none'" in html and "http://" not in html and "https://" not in html
    assert "<script" not in html
    sections = re.findall(r'<section id="lesson(\d+)">(.*?)</section>', html, re.DOTALL)
    assert len(sections) == 14
    for i, (index, text) in enumerate(sections):
        assert int(index) == i and f'href="#lesson{i}"' in html
        formula = re.search(r"<math .*?</math>", text, re.DOTALL)
        assert formula and ElementTree.fromstring(formula[0]).tag == "math"
        if i >= 9:
            figure = re.search(r"<svg .*?</svg>", text, re.DOTALL)
            assert figure and ElementTree.fromstring(figure[0]).findtext("title")
    for term in ["单应性逆投影", "双向回程背隙", "Fréchet", "0.5 mm", "电磁铁回归", "混淆矩阵"]:
        assert term in html
    assert "&lt;footer&gt;" in document("safe", "", "<footer>")


def test_report_provenance_and_refill():
    with SessionStore(":memory:") as db:
        baseline = db.create_run(
            Run(
                run_id="a&<b>",
                name="真人",
                role="human_baseline",
                baseline_source="recorded_human",
            )
        )
        other = synthetic_reference(db, slots=1, actions=4, role="loom_candidate")
        report = analyze(
            db, baseline.run_id, other.run_id, load_config().analysis, "matrix_anti_mutex"
        )
    report.health["refill_url"] = "javascript:alert(1)"
    report.health["gaps"].append("<script>oops</script>")
    html = report_html(report)
    assert html.count("<math ") == 9 and html.count("<svg ") == 5
    assert "评测溯源" in html and "还差 20 条" in html and "节律漂移" in html
    assert 'href="/mobile?run_id=a%26%3Cb%3E"' in html
    assert "<script" not in html and "javascript:" not in html
    assert "模型未计分" in html and "专项审查证据" in html
    old = report.model_copy(deep=True)
    old.banner, old.provenance, old.health = "虚拟闭环参考", "virtual_stage", {}
    assert "历史报告未记录" in source(old)
    diff = diff_html(old, report)
    assert "前次 · 评测溯源" in diff and "本次 · 评测溯源" in diff
    assert "虚拟闭环参考" in diff and "内部联调参考" in diff
    assert "采集条件或计分权重发生变化" in diff
