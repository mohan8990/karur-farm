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


@pytest.fixture
def tmp_project(tmp_path: Path):
    """A throwaway project root with a copy of config/ (data/reports empty)."""
    shutil.copytree(REPO / "config", tmp_path / "config")
    (tmp_path / "data").mkdir()
    (tmp_path / "reports").mkdir()
    return get_paths(tmp_path)
