import json
from pathlib import Path

from ..models import ArenaReport


def write_json(report: ArenaReport, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report.model_dump(mode="json"), ensure_ascii=False, allow_nan=False, indent=2),
        encoding="utf8",
    )


def read_json(path: Path) -> ArenaReport:
    return ArenaReport.model_validate_json(path.read_bytes())
