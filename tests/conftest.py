from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from farm.config import get_paths

REPO = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES


def copy_project(root: Path):
    """Copy config/ and data/manual/ into ``root`` (data/reports otherwise empty)."""
    shutil.copytree(REPO / "config", root / "config")
    (root / "data").mkdir(exist_ok=True)
    shutil.copytree(REPO / "data" / "manual", root / "data" / "manual")
    (root / "reports").mkdir(exist_ok=True)
    return get_paths(root)


@pytest.fixture
def tmp_project(tmp_path: Path):
    """A throwaway project root with a copy of config/ and data/manual/."""
    return copy_project(tmp_path)
