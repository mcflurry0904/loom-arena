"""Validate the whole catalog before offering a paper. Never use user input as a path."""

from functools import lru_cache
from pathlib import Path

import yaml

from ..config import ArenaConfig, Mix, resolve_arena_config_path
from ..physical.schemas import Exam

PAPERS = {
    "physical": (
        "quick_check",
        "standard_physical",
        "backlash_corner_torture",
        "solenoid_fatigue",
        "multi_slot_relay",
        "puppet_human_mirror",
    ),
    "behavioral": (
        "feed_scroll_audit",
        "chat_typing_audit",
        "matrix_anti_mutex",
        "adversarial_blind_audit",
    ),
}


@lru_cache(maxsize=32)
def _parse(text: str) -> Exam:
    # Cache by actual content, so an in-place YAML edit takes effect on the next lookup.
    exam = Exam.model_validate(yaml.safe_load(text))
    for items in (exam.scenarios, exam.focus, [step.label for step in exam.steps]):
        if any(not item.strip() for item in items) or len(set(items)) != len(items):
            raise ValueError(f"{exam.id} 的场景、审查项与题目标签须非空且各自唯一")
    return exam


def load_catalog(directory: Path) -> dict[str, Exam]:
    catalog = {}
    for kind, names in PAPERS.items():
        for name in names:
            file = directory / kind / f"{name}.yaml"
            exam = _parse(file.read_text(encoding="utf8"))
            if exam.id != name or exam.kind != kind:
                raise ValueError(f"考卷 ID 或类型与路径不符：{file}")
            catalog[name] = exam.model_copy(deep=True)
    return catalog


def _catalog() -> dict[str, Exam]:
    return load_catalog(resolve_arena_config_path().parent / "exams")


def get_exam(exam_id: str) -> Exam:
    exam = _catalog().get(exam_id)
    if exam is None:
        raise ValueError(f"未注册的考卷 {exam_id}")
    return exam


def apply_scenario(cfg: ArenaConfig, exam_id: str) -> None:
    """Configure data collection only. Call with the per-job copy of the config."""
    if exam_id == "feed_scroll_audit":
        cfg.probe.scenario_mix = Mix(swipe_deck=1, chat_dm=0)
    elif exam_id == "chat_typing_audit":
        cfg.probe.scenario_mix = Mix(swipe_deck=0, chat_dm=1)


def list_exams(
    *,
    kind: str | None = None,
    difficulty: str | None = None,
    scenario: str | None = None,
    max_seconds: int | None = None,
) -> list[Exam]:
    return [
        exam
        for exam in _catalog().values()
        if (kind is None or exam.kind == kind)
        and (difficulty is None or exam.difficulty == difficulty)
        and (scenario is None or scenario in exam.scenarios)
        and (max_seconds is None or exam.seconds <= max_seconds)
    ]
