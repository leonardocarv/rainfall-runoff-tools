from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def repo_root() -> Path:
    return ROOT


@pytest.fixture
def synthetic_config_path() -> Path:
    return ROOT / "tests" / "fixtures" / "synthetic_estuary.yaml"
