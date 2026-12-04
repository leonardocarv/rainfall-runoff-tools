"""Case configuration schema.

A case file describes one estuary. Fields that still await a user decision are
allowed to be ``null``; :meth:`CaseConfig.pending_fields` lists them so that a
workflow step can refuse to run until the relevant decision is recorded.
Relative paths are resolved against the directory of the configuration file.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    field_validator,
    model_validator,
)

# Strictly positive and finite (rejects inf/nan).
PosFinite = Annotated[float, Field(gt=0, allow_inf_nan=False)]

ProviderName = Literal["era5", "era5_land", "ifs", "gfs", "wrf"]
ExportFormat = Literal["csv", "netcdf"]


def _default_formats() -> list[ExportFormat]:
    return ["csv", "netcdf"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RegionConfig(_Strict):
    estuary_polygon: Path | None = None
    outlet_inventory: Path | None = None
    projected_crs: str | None = None

    @field_validator("projected_crs")
    @classmethod
    def _crs_must_be_projected(cls, value: str | None) -> str | None:
        if value is None:
            return value
        from pyproj import CRS
        from pyproj.exceptions import CRSError

        try:
            crs = CRS.from_user_input(value)
        except CRSError as exc:
            raise ValueError(f"unknown CRS {value!r}: {exc}") from None
        if not crs.is_projected:
            raise ValueError(f"projected_crs must be a projected CRS, got {crs.name!r}")
        return value


class TerrainConfig(_Strict):
    max_native_pixel_size_m: PosFinite
    source: str | None = None
    conditioning_method: str | None = None


class ForcingConfig(_Strict):
    provider: ProviderName | None = None  # hindcast / analysis forcing
    forecast_provider: ProviderName | None = None  # forecast forcing (kept separate)
    start_utc: datetime | None = None
    end_utc: datetime | None = None
    output_interval_minutes: PositiveInt | None = None
    bias_correction: str | None = None

    @field_validator("start_utc", "end_utc", mode="before")
    @classmethod
    def _no_epoch_numbers(cls, value: Any) -> Any:
        if isinstance(value, (int, float)) or (isinstance(value, str) and value.strip().isdigit()):
            raise ValueError("times must be ISO 8601 strings with Z, not epoch numbers")
        return value

    @field_validator("start_utc", "end_utc")
    @classmethod
    def _must_be_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return value
        if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(None):
            raise ValueError("times must be timezone-aware UTC (e.g. 2020-01-01T00:00:00Z)")
        return value

    @model_validator(mode="after")
    def _ordered(self) -> ForcingConfig:
        if self.start_utc and self.end_utc and self.end_utc <= self.start_utc:
            raise ValueError("forcing.end_utc must be after forcing.start_utc")
        return self


class ModelConfig(_Strict):
    type: str | None = None
    timestep_minutes: PositiveInt | None = None
    warmup_days: PositiveInt | None = None
    parameter_file: Path | None = None


class ReferencesConfig(_Strict):
    library_path: Path


class PathsConfig(_Strict):
    raw: Path
    processed: Path
    runs: Path
    cache: Path | None = None


class StorageConfig(_Strict):
    """Disk budget in GB (10**9 bytes)."""

    raw_gb: PosFinite
    processed_gb: PosFinite
    cache_gb: PosFinite
    ceiling_gb: PosFinite
    warn_fraction: float = Field(default=0.9, gt=0, le=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def _within_ceiling(self) -> StorageConfig:
        if self.raw_gb + self.processed_gb + self.cache_gb > self.ceiling_gb:
            raise ValueError("storage: raw + processed + cache budgets exceed ceiling_gb")
        return self


class ExportConfig(_Strict):
    formats: list[ExportFormat] = Field(default_factory=_default_formats)
    delft3d: bool = False
    roms: bool = False


class Withdrawal(_Strict):
    """Constant abstraction subtracted from an outlet's discharge (D020)."""

    outlet_id: str
    name: str = Field(pattern=r"^[a-z0-9_]+$")
    rate_m3s: float = Field(gt=0)
    source: str = ""


class PublishConfig(_Strict):
    """Delivery to an S3-compatible bucket (D023). ``env_file`` holds R2_* credentials and is
    machine-local (never committed); ``~`` is expanded."""

    env_file: str
    prefix: str = Field(pattern=r"^[A-Za-z0-9_./-]+$")
    retention_days: int = Field(default=7, ge=1)
    hindcast_start_utc: datetime

    @field_validator("hindcast_start_utc")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(None):
            raise ValueError("hindcast_start_utc must be timezone-aware UTC")
        return value


class OperationalConfig(_Strict):
    """Operational hindcast + forecast chain (D018). Paths relative to the config file."""

    catchments_raster: Path
    catchments_table: Path
    parameter_table: Path
    temperature_parameter_table: Path | None = None  # D019; None = discharge only
    outlet_parameter_tables: dict[str, Path] = Field(default_factory=dict)  # D021
    withdrawals: list[Withdrawal] = Field(default_factory=list)  # D020
    publish: PublishConfig | None = None  # D023
    era5_dirs: list[Path]
    era5_update_dir: Path
    gfs_dir: Path
    forecast_provider: Literal["gfs", "ifs"] = "gfs"  # D022: ifs with gfs fallback
    ifs_dir: Path | None = None
    state_dir: Path
    output_dir: Path
    log_dir: Path
    bbox_nwse: tuple[float, float, float, float]
    spinup_start_utc: datetime
    forecast_hours: int = Field(default=120, ge=1, le=120)
    max_cycle_age_hours: int = Field(default=24, ge=0, le=72)
    bridge_max_days: int = Field(default=9, ge=1, le=10)
    era5_latency_days: int = Field(default=5, ge=0)
    hindcast_days_in_product: int = Field(default=10, ge=0)
    validated_outlets: list[str] = Field(default_factory=list)

    @field_validator("spinup_start_utc")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(None):
            raise ValueError("spinup_start_utc must be timezone-aware UTC")
        if value.minute or value.second or value.microsecond:
            raise ValueError("spinup_start_utc must be on the hour")
        return value

    @model_validator(mode="after")
    def _ifs_dir(self) -> OperationalConfig:
        if self.forecast_provider == "ifs" and self.ifs_dir is None:
            raise ValueError("forecast_provider ifs needs ifs_dir")
        return self

    @model_validator(mode="after")
    def _box(self) -> OperationalConfig:
        n, w, s, e = self.bbox_nwse
        if not (n > s and e > w):
            raise ValueError("bbox_nwse must be north > south and east > west")
        return self


class CaseConfig(_Strict):
    case_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    region: RegionConfig
    terrain: TerrainConfig
    forcing: ForcingConfig
    model: ModelConfig
    references: ReferencesConfig
    paths: PathsConfig
    storage: StorageConfig | None = None
    export: ExportConfig = Field(default_factory=ExportConfig)
    operational: OperationalConfig | None = None
    base_dir: Path = Field(default=Path("."), exclude=True)

    def resolve(self, path: Path) -> Path:
        """Resolve a configured path relative to the configuration file."""
        path = path.expanduser()
        return (path if path.is_absolute() else self.base_dir / path).resolve()

    def pending_fields(self) -> list[str]:
        """Dotted names of fields still ``null`` (decisions not yet recorded)."""
        pending: list[str] = []
        for section in ("region", "terrain", "forcing", "model"):
            for name, value in getattr(self, section).model_dump().items():
                if value is None:
                    pending.append(f"{section}.{name}")
        if self.storage is None:
            pending.append("storage")
        return pending


def load_config(path: str | Path) -> CaseConfig:
    """Load and validate a case configuration file."""
    path = Path(path)
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: configuration must be a mapping")
    data["base_dir"] = path.resolve().parent
    return CaseConfig.model_validate(data)
