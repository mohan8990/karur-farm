"""Project paths and YAML config loading."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


def project_root() -> Path:
    """Repository root. Override with the KARUR_FARM_ROOT env var."""
    env = os.environ.get("KARUR_FARM_ROOT")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Paths:
    """All filesystem locations used by the pipeline."""

    root: Path

    @property
    def config(self) -> Path:
        return self.root / "config"

    @property
    def data(self) -> Path:
        return self.root / "data"

    @property
    def raw(self) -> Path:
        return self.data / "raw"

    @property
    def parquet(self) -> Path:
        return self.data / "parquet"

    @property
    def duckdb(self) -> Path:
        return self.data / "karur.duckdb"

    @property
    def reports(self) -> Path:
        return self.root / "reports"


def get_paths(root: Path | None = None) -> Paths:
    return Paths(root or project_root())


def load_yaml(path: Path) -> Any:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


@dataclass
class Crop:
    """One crop's agronomic + economic parameters (see config/crops.yaml)."""

    key: str
    display_name: str
    commodity: str
    duration_days: int
    planting_months: list[int]
    yield_t_per_acre: dict[str, float]
    cost_per_acre: dict[str, float]
    soil_ok: list[str]
    harvest_span_days: int = 0
    variety_filter: list[str] = field(default_factory=list)
    farmgate_discount: float = 0.85
    enabled: bool = True
    perennial: bool = False

    @property
    def total_cost_per_acre(self) -> float:
        return float(sum(self.cost_per_acre.values()))

    def yield_t(self, irrigation: str) -> float:
        return float(self.yield_t_per_acre[irrigation])

    def breakeven_modal(self, irrigation: str) -> float:
        """Mandi modal price (Rs/quintal) at which revenue just covers cash cost."""
        quintals = self.yield_t(irrigation) * 10.0
        return self.total_cost_per_acre / (quintals * self.farmgate_discount)


@dataclass
class CropConfig:
    crops: dict[str, Crop]
    farmgate_discount: float = 0.85
    irrigation: str = "flood"
    turnaround_days: int = 15
    harvest_window_pad_days: int = 10

    def enabled(self) -> dict[str, Crop]:
        return {k: c for k, c in self.crops.items() if c.enabled and not c.perennial}


def load_crops(path: Path) -> CropConfig:
    raw = load_yaml(path)
    d = raw.get("defaults", {})
    disc = float(d.get("farmgate_discount", 0.85))
    crops: dict[str, Crop] = {}
    for key, c in raw["crops"].items():
        crops[key] = Crop(
            key=key,
            display_name=c.get("display_name", key),
            commodity=c["commodity"],
            duration_days=int(c["duration_days"]),
            planting_months=[int(m) for m in c["planting_months"]],
            yield_t_per_acre={k: float(v) for k, v in c["yield_t_per_acre"].items()},
            cost_per_acre={k: float(v) for k, v in c["cost_per_acre"].items()},
            soil_ok=list(c.get("soil_ok", ["red"])),
            harvest_span_days=int(c.get("harvest_span_days", 0)),
            variety_filter=list(c.get("variety_filter") or []),
            farmgate_discount=float(c.get("farmgate_discount", disc)),
            enabled=bool(c.get("enabled", True)),
            perennial=bool(c.get("perennial", False)),
        )
    return CropConfig(
        crops=crops,
        farmgate_discount=disc,
        irrigation=str(d.get("irrigation", "flood")),
        turnaround_days=int(d.get("turnaround_days", 15)),
        harvest_window_pad_days=int(d.get("harvest_window_pad_days", 10)),
    )


@dataclass
class Plot:
    id: str
    acres: float
    soil: str
    water_source: str | None = None


def load_plots(path: Path) -> list[Plot]:
    raw = load_yaml(path)
    return [
        Plot(id=str(p["id"]), acres=float(p["acres"]), soil=str(p["soil"]),
             water_source=p.get("water_source"))
        for p in raw["plots"]
    ]


@dataclass
class Market:
    state: str
    district: str
    market: str
    aliases: list[str]
    role: str = "local"
    commodities: list[str] | None = None  # None = all configured commodities
    district_id: int | None = None
    market_id: int | None = None


def load_markets(path: Path) -> list[Market]:
    raw = load_yaml(path)
    out = []
    for m in raw["markets"]:
        out.append(Market(
            state=m["state"], district=m["district"], market=m["market"],
            aliases=list(m.get("aliases") or [m["market"]]),
            role=m.get("role", "local"), commodities=m.get("commodities"),
            district_id=m.get("district_id"), market_id=m.get("market_id"),
        ))
    return out


def load_ids(path: Path) -> dict[str, Any]:
    return load_yaml(path)
