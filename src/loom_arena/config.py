"""Strict YAML configuration, rooted at the project containing arena.yaml."""

import re
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    PositiveFloat,
    PositiveInt,
    model_validator,
)

Probability = Annotated[float, Field(ge=0, le=1)]
Popup = Literal["match_modal", "promo_popup", "slide_captcha"]
Mode = Literal["gateway", "sim_local"]


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Server(Config):
    host: str
    port: int = Field(ge=1, le=65535)
    db_path: Path
    artifacts_dir: Path
    cors_allow_origins: list[str]


class Gateway(Config):
    base_url: str = Field(pattern=r"^https?://[^/]+")
    rack_id: str = Field(pattern=r"^[\w-]+$")
    timeout_sec: PositiveFloat


class Stage(Config):
    ws_base_url: str = Field(pattern=r"^wss?://[^/]+")
    http_base_url: str = Field(pattern=r"^https?://[^/]+")
    prefer_mock_phone_ws: bool


class Interference(Config):
    enabled: bool
    default_probability: Probability
    types: list[Popup] = Field(min_length=1)


class Cloth(Config):
    external_origin: Annotated[str, Field(pattern=r"^https?://[^/]+/?$")] | None
    default_screen_size_px: tuple[PositiveInt, PositiveInt]
    interference: Interference


class Weights(Config):
    l1_micro: NonNegativeFloat
    l2_session: NonNegativeFloat
    l3_matrix: NonNegativeFloat
    ensemble_ml: NonNegativeFloat


class Thresholds(Config):
    pass_max_score: float = Field(ge=0)
    warn_max_score: float = Field(le=100)


class Analysis(Config):
    min_swipes_for_l1: PositiveInt
    min_taps_for_l1: PositiveInt
    min_actions_for_l2: PositiveInt
    min_slots_for_l3: int = Field(ge=2)
    permutation_trials: PositiveInt
    random_seed: int = Field(ge=0, lt=2**32)
    layer_weights: Weights
    verdict_thresholds: Thresholds

    @model_validator(mode="after")
    def validate_scoring(self) -> Self:
        t = self.verdict_thresholds
        if t.pass_max_score >= t.warn_max_score or not sum(
            self.layer_weights.model_dump().values()
        ):
            raise ValueError("Invalid scoring thresholds or weights")
        return self


class Mix(Config):
    swipe_deck: Probability = 0.6
    chat_dm: Probability = 0.4


class Probe(Config):
    mode: Mode = "sim_local"
    slots: list[str] = Field(
        default_factory=lambda: [f"phone_{i:02}" for i in range(1, 9)], min_length=1
    )
    actions_per_slot: PositiveInt = 80
    scenario_mix: Mix = Mix()

    @model_validator(mode="after")
    def validate_plan(self) -> Self:
        if len(set(self.slots)) != len(self.slots) or not all(self.slots):
            raise ValueError("Slot ids must be unique and nonempty")
        if abs(self.scenario_mix.swipe_deck + self.scenario_mix.chat_dm - 1) > 1e-6:
            raise ValueError("Scene weights must sum to one")
        return self


class ArenaConfig(Config):
    arena: Server
    gateway: Gateway
    virtual_stage: Stage
    cloth: Cloth
    analysis: Analysis
    probe: Probe = Probe()


class Scheduling(Config):
    policy: Literal["round_robin", "weighted_random_burst"]
    burst_actions_min: PositiveInt
    burst_actions_max: PositiveInt
    inter_action_sec_mean: PositiveFloat
    inter_action_sec_std: NonNegativeFloat
    inter_slot_extra_pause_sec: tuple[NonNegativeFloat, NonNegativeFloat]
    content_adaptive: bool


class Kinematics(Config):
    bezier_smooth_only: bool
    tremor_amplitude_px: NonNegativeFloat
    tap_sigma_px: NonNegativeFloat
    tap_hard_clip_px: PositiveFloat
    swipe_duration_ms_range: tuple[PositiveFloat, PositiveFloat]
    key_flight_ms_mean: PositiveFloat
    key_flight_ms_std: NonNegativeFloat
    backspace_prob: Probability


class Behavior(Config):
    like_ratio: Probability
    streak_alternating_bias: Probability
    detail_open_prob: Probability
    popup_reaction_ms_mean: PositiveFloat
    popup_reaction_ms_std: NonNegativeFloat


class Strategy(Config):
    name: str
    description: str
    seed: int = Field(ge=0)
    scheduling: Scheduling
    kinematics_sim: Kinematics
    behavior: Behavior

    @model_validator(mode="after")
    def ranges(self) -> Self:
        s = self.scheduling
        if any(
            a > b
            for a, b in [
                (s.burst_actions_min, s.burst_actions_max),
                s.inter_slot_extra_pause_sec,
                self.kinematics_sim.swipe_duration_ms_range,
            ]
        ):
            raise ValueError("Reversed range")
        return self


def resolve_arena_config_path(path: Path | str | None = None) -> Path:
    if path:
        return Path(path).resolve(strict=True)
    cwd = Path.cwd()
    for root in (cwd, *cwd.parents, Path(__file__).resolve().parents[2]):
        candidate = root / "config" / "arena.yaml"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("config/arena.yaml")


def _named(folder: Path, name: str) -> Path:
    if not re.fullmatch(r"[\w-]+", name):
        raise ValueError("Invalid configuration name")
    return folder / f"{name}.yaml"


def _read(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf8"))
    if not isinstance(data, dict):
        raise TypeError(f"Expected mapping in {path}")
    return data


def _merge(base: dict[str, Any], override: dict[str, Any]) -> None:
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(base.get(key), dict):
            _merge(base[key], val)
        else:
            base[key] = val


def _config_files(
    path: Path | str | None, preset: str | None = None
) -> tuple[Path, dict[str, Any]]:
    """A generated overlay inherits the base file's paths and named resources."""
    file = resolve_arena_config_path(path)
    data = _read(file)
    overrides: dict[str, Any] = {}
    if "base_config" in data:
        parent = data.pop("base_config")
        if not isinstance(parent, str) or not parent.strip():
            raise ValueError("base_config must name an arena YAML file")
        file = (file.parent / parent).resolve(strict=True)
        overrides, data = data, _read(file)
        if "base_config" in data:
            raise ValueError("Nested base_config overlays are not supported")
    if preset:
        _merge(data, _read(_named(file.parent / "presets", preset)))
    # An orchestrator's allocated ports and slots must survive a preset selection.
    _merge(data, overrides)
    return file, data


def load_config(path: Path | str | None = None, preset: str | None = None) -> ArenaConfig:
    file, data = _config_files(path, preset)
    config = ArenaConfig.model_validate(data)
    root = file.parent.parent if file.parent.name == "config" else file.parent
    config.arena.db_path = root / config.arena.db_path
    config.arena.artifacts_dir = root / config.arena.artifacts_dir
    return config


def strategy_directory(path: Path | str | None = None) -> Path:
    file, _ = _config_files(path)
    return file.parent / "probes"


def load_strategy(name: str, path: Path | str | None = None) -> Strategy:
    file = _named(strategy_directory(path), name)
    strategy = Strategy.model_validate(_read(file)["probe"])
    if strategy.name != name:
        raise ValueError("Strategy name mismatch")
    return strategy
