import json
import re
import shutil
from pathlib import Path
from xml.etree import ElementTree

from typer.testing import CliRunner

from loom_arena.cli import app
from loom_arena.config import load_config, resolve_arena_config_path
from loom_arena.engine.analyzer import analyze
from loom_arena.engine.baseline import synthetic_reference
from loom_arena.report.diff import Change, changes
from loom_arena.report.html_writer import write_html
from loom_arena.report.json_writer import read_json
from loom_arena.storage import SessionStore


def invoke(*args):
    res = CliRunner().invoke(app, list(map(str, args)))
    assert res.exit_code == 0, (res.exception, res.output)
    return res.output


def isolated(tmp_path: Path, monkeypatch):
    shutil.copytree(resolve_arena_config_path().parent, tmp_path / "config")
    monkeypatch.chdir(tmp_path)


def check_html(path):
    html = path.read_text(encoding="utf8")
    assert "default-src 'none'; style-src 'unsafe-inline'; img-src data:;" in html
    assert "http://" not in html and "https://" not in html and "<script" not in html
    assert "synthetic_reference" in html and "#FFFFFF" in html and "tabular-nums" in html
    figures = re.findall(r"<svg.*?</svg>", html, re.DOTALL)
    assert len(figures) == 5
    for f in figures:
        assert ElementTree.fromstring(f).tag == "svg"
    return html


def test_offline_files(tmp_path, monkeypatch):
    isolated(tmp_path, monkeypatch)
    assert "OK" in invoke("validate-config", "--preset", "virtual")
    assert "IMPROVED" in invoke("demo-offline")
    root = next((tmp_path / "artifacts").iterdir())
    reports = []
    for name in ["naive_round_robin", "burst_randomized"]:
        file = root / name / "arena_report.json"
        report = read_json(file)
        reports.append(report)
        assert report.candidate.name == name and report.baseline_source == "synthetic_reference"
        html = check_html(file.with_suffix(".html"))
        assert report.verdict in html
        assert "样本不足" not in html
        assert (
            report.charts["candidate"]["target"]
            == report.charts["baseline"]["target"]
            == "btn_like"
        )
        assert "<polygon" in html
        json.dumps(json.loads(file.read_text(encoding="utf8")), allow_nan=False)
    old, new = reports
    html = check_html(root / "naive_round_robin" / "arena_report.html")
    assert "loom-gateway" in html and "loom-motion" not in html
    assert "window_mutex_p_value" in html and "decision_iai_sec" in html
    assert "IMPROVED" in check_html(root / "arena_diff.html")
    assert changes(new, old)[0].status == "REGRESSED"
    assert Change("x", 1, 2).status == "UNCHANGED"
    assert Change("x", None, 3).status == "N/A"
    assert "REGRESSED" in invoke(
        "diff",
        root / new.candidate.name / "arena_report.json",
        root / old.candidate.name / "arena_report.json",
        "--html",
        "reverse.html",
    )
    assert old.baseline.run_id in invoke("runs")
    invoke("export", old.baseline.run_id, "reference.jsonl")
    assert (tmp_path / "reference.jsonl").exists()
    assert "sim_probe" in invoke("probe", "--actions-per-slot", "1")
    assert "HIGH_RISK" in invoke(
        "analyze",
        "--candidate",
        old.candidate.run_id,
        "--baseline",
        old.baseline.run_id,
        "--output",
        "recomputed",
    )


def test_minimal(tmp_path, monkeypatch):
    isolated(tmp_path, monkeypatch)
    file = tmp_path / "config" / "arena.yaml"
    with file.open("a", encoding="utf8") as f:
        f.write("\nprobe:\n  slots: [one]\n  actions_per_slot: 1\n")
    invoke("demo-offline")
    path = next((tmp_path / "artifacts").rglob("arena_report.html"))
    assert "not_applicable" in check_html(path)


def test_outlier_chart_clipping(tmp_path):
    cfg = load_config()
    with SessionStore(":memory:") as db:
        ref = synthetic_reference(db, seed=1, slots=2, actions=20)
        cand = synthetic_reference(db, seed=2, slots=2, actions=20, role="loom_candidate")
        report = analyze(db, ref.run_id, cand.run_id, cfg.analysis)
    report.charts["baseline"]["iai"] = [1.2 + 0.1 * (i % 4) for i in range(15)]
    report.charts["candidate"]["iai"] = [1.5 + 0.1 * (i % 5) for i in range(30)] + [644.0]
    report.charts["baseline"]["content"] = [(0.3 + 0.02 * i, 1800.0) for i in range(15)]
    report.charts["candidate"]["content"] = [(0.4, 2200.0) for _ in range(30)] + [(0.8, 656000.0)]
    out = tmp_path / "outlier_report.html"
    write_html(report, out)
    html = check_html(out)
    assert html.count("截断 1 个离群点") == 2
    assert ">644<" not in html and ">656<" not in html
