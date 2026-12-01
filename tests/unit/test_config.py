import copy

import pytest
import yaml
from pydantic import ValidationError

from rainfall_runoff.config import CaseConfig, load_config


@pytest.fixture
def base(synthetic_config_path):
    return yaml.safe_load(synthetic_config_path.read_text())


def test_guanabara_example_is_valid_with_pending_decisions(repo_root):
    cfg = load_config(repo_root / "configs" / "guanabara.example.yaml")
    assert cfg.terrain.max_native_pixel_size_m == 30
    assert cfg.storage is not None and cfg.storage.ceiling_gb == 40
    pending = cfg.pending_fields()
    assert cfg.terrain.source == "anadem_v1"
    assert cfg.resolve(cfg.region.estuary_polygon).is_file()
    for field in ("terrain.conditioning_method", "model.type"):
        assert field in pending
    assert cfg.resolve(cfg.paths.raw) == repo_root / "data" / "raw"
    assert cfg.forcing.provider == "era5" and cfg.forcing.forecast_provider == "gfs"
    assert cfg.region.projected_crs == "EPSG:32723"
    assert cfg.resolve(cfg.region.outlet_inventory).is_file()


def test_synthetic_case_has_no_pending(synthetic_config_path):
    cfg = load_config(synthetic_config_path)
    assert cfg.pending_fields() == []
    assert cfg.resolve(cfg.paths.raw) == synthetic_config_path.parent / "work" / "raw"


@pytest.mark.parametrize(
    "path, value",
    [
        (("forcing", "start_utc"), "2020-01-01T00:00:00"),  # naive time
        (("forcing", "start_utc"), "2020-01-01T00:00:00-03:00"),  # not UTC
        (("forcing", "end_utc"), "2019-01-01T00:00:00Z"),  # before start
        (("region", "projected_crs"), "EPSG:4326"),  # geographic
        (("terrain", "max_native_pixel_size_m"), 0),
        (("storage", "raw_gb"), 50),  # exceeds ceiling
        (("forcing", "provider"), "unknown"),
        (("case_id",), "Bad Case"),
        (("terrain", "unexpected_key"), 1),
        (("region", "projected_crs"), "EPSG:999999"),  # unknown CRS
        (("forcing", "start_utc"), 0),  # epoch number
        (("forcing", "start_utc"), "1577836800"),
        (("storage", "ceiling_gb"), float("inf")),
        (("terrain", "max_native_pixel_size_m"), float("nan")),
    ],
)
def test_invalid_values_rejected(base, path, value):
    data = copy.deepcopy(base)
    target = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ValidationError):
        CaseConfig.model_validate(data)


def test_home_paths_are_expanded(synthetic_config_path):
    cfg = load_config(synthetic_config_path)
    from pathlib import Path

    assert cfg.resolve(Path("~/x")) == Path.home() / "x"
