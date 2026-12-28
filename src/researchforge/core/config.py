"""Typed, validated configuration system (WP1.5).

Precedence (lowest to highest):
1. Safe application defaults
2. Optional TOML configuration file
3. Environment variables (`RF_*`)
4. Explicit CLI / programmatic overrides
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any, Literal

from platformdirs import user_cache_dir, user_config_dir, user_data_dir, user_log_dir
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic import ValidationError as PydanticValidationError

from researchforge import __version__
from researchforge.core.errors import ConfigurationError, PathSecurityError
from researchforge.core.models import ResourceBudget
from researchforge.security.paths import validate_directory_root
from researchforge.security.redaction import redact_mapping

APP_NAME = "ResearchForgeAI"
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


def _default_data_dir() -> Path:
    return Path(user_data_dir(APP_NAME, appauthor=False))


def _default_cache_dir() -> Path:
    return Path(user_cache_dir(APP_NAME, appauthor=False))


def _default_log_dir() -> Path:
    return Path(user_log_dir(APP_NAME, appauthor=False))


def _default_config_dir() -> Path:
    return Path(user_config_dir(APP_NAME, appauthor=False))


def _default_artifact_dir() -> Path:
    return _default_data_dir() / "artifacts"


class RuntimePaths(BaseModel):
    """OS-appropriate runtime directories outside OneDrive by default."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    data_dir: Path = Field(default_factory=_default_data_dir)
    cache_dir: Path = Field(default_factory=_default_cache_dir)
    log_dir: Path = Field(default_factory=_default_log_dir)
    artifact_dir: Path = Field(default_factory=_default_artifact_dir)
    config_dir: Path = Field(default_factory=_default_config_dir)

    @field_validator("data_dir", "cache_dir", "log_dir", "artifact_dir", "config_dir")
    @classmethod
    def _validate_path(cls, value: Path) -> Path:
        try:
            return validate_directory_root(value)
        except PathSecurityError as exc:
            raise ValueError(str(exc)) from exc

    @property
    def database_path(self) -> Path:
        return self.data_dir / "db" / "researchforge.sqlite"

    @property
    def audit_log_path(self) -> Path:
        return self.log_dir / "audit_events.jsonl"

    @property
    def app_log_path(self) -> Path:
        return self.log_dir / "researchforge.jsonl"

    def ensure_directories(self) -> None:
        """Create configured runtime directories if they do not exist."""
        for directory in (
            self.data_dir,
            self.data_dir / "db",
            self.cache_dir,
            self.log_dir,
            self.artifact_dir,
            self.config_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


class AppConfig(BaseModel):
    """Validated top-level application configuration."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    app_name: str = Field(default=APP_NAME)
    app_version: str = Field(default=__version__)
    environment: Literal["development", "testing", "production"] = Field(default="development")
    log_level: LogLevel = Field(default="INFO")
    log_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    log_backup_count: int = Field(default=3, ge=1, le=50)
    enable_audit_log: bool = Field(default=True)
    allow_network: bool = Field(default=False)
    allow_untrusted_execution: bool = Field(default=False)
    paths: RuntimePaths = Field(default_factory=RuntimePaths)
    budgets: ResourceBudget = Field(default_factory=ResourceBudget)

    @field_validator("allow_untrusted_execution")
    @classmethod
    def _disallow_untrusted_phase1(cls, value: bool) -> bool:
        if value:
            raise ValueError(
                "allow_untrusted_execution cannot be enabled during Phase 1 (no sandbox)."
            )
        return value

    def to_redacted_dict(self) -> dict[str, Any]:
        """Serialize configuration with paths as strings and secrets redacted."""
        raw = self.model_dump(mode="json")
        return redact_mapping(raw)


_ENV_TOP_LEVEL_MAP: dict[str, str] = {
    "RF_ENVIRONMENT": "environment",
    "RF_LOG_LEVEL": "log_level",
    "RF_LOG_MAX_BYTES": "log_max_bytes",
    "RF_LOG_BACKUP_COUNT": "log_backup_count",
    "RF_ENABLE_AUDIT_LOG": "enable_audit_log",
    "RF_ALLOW_NETWORK": "allow_network",
    "RF_ALLOW_UNTRUSTED_EXECUTION": "allow_untrusted_execution",
}

_ENV_PATH_MAP: dict[str, str] = {
    "RF_DATA_DIR": "data_dir",
    "RF_CACHE_DIR": "cache_dir",
    "RF_LOG_DIR": "log_dir",
    "RF_ARTIFACT_DIR": "artifact_dir",
    "RF_CONFIG_DIR": "config_dir",
}

_ENV_BUDGET_MAP: dict[str, str] = {
    "RF_MAX_STEPS": "max_steps",
    "RF_MAX_WALL_SECONDS": "max_wall_seconds",
    "RF_MAX_MEMORY_MB": "max_memory_mb",
    "RF_MIN_FREE_DISK_GB": "min_free_disk_gb",
    "RF_MAX_TOKENS": "max_tokens",
    "RF_MAX_COST_USD": "max_cost_usd",
}


def _load_toml_file(config_file: Path) -> dict[str, Any]:
    if not config_file.exists():
        raise ConfigurationError(f"Configuration file not found: {config_file}")
    try:
        content = config_file.read_bytes()
        parsed = tomllib.loads(content.decode("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ConfigurationError(f"Invalid TOML configuration '{config_file}': {exc}") from exc
    if not isinstance(parsed, dict):
        raise ConfigurationError(f"Configuration file root must be a table: {config_file}")
    return parsed


def _deep_merge(base: dict[str, Any], updates: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in updates.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _read_env_layer(env: dict[str, str]) -> dict[str, Any]:
    layer: dict[str, Any] = {}
    for env_key, field_name in _ENV_TOP_LEVEL_MAP.items():
        if env_key in env:
            layer[field_name] = env[env_key]

    paths: dict[str, Any] = {}
    for env_key, field_name in _ENV_PATH_MAP.items():
        if env_key in env:
            paths[field_name] = Path(env[env_key])
    if paths:
        if "data_dir" in paths and "artifact_dir" not in paths:
            paths["artifact_dir"] = paths["data_dir"] / "artifacts"
        layer["paths"] = paths

    budgets: dict[str, Any] = {}
    for env_key, field_name in _ENV_BUDGET_MAP.items():
        if env_key in env:
            budgets[field_name] = env[env_key]
    if budgets:
        layer["budgets"] = budgets

    return layer


def load_config(
    *,
    config_file: Path | None = None,
    overrides: dict[str, Any] | None = None,
    environ: dict[str, str] | None = None,
) -> AppConfig:
    """Load and validate configuration applying defaults < file < env < overrides."""
    merged: dict[str, Any] = {}

    if config_file is not None:
        merged = _deep_merge(merged, _load_toml_file(config_file))

    env_source = dict(os.environ) if environ is None else environ
    merged = _deep_merge(merged, _read_env_layer(env_source))

    if overrides:
        merged = _deep_merge(merged, overrides)

    try:
        return AppConfig.model_validate(merged)
    except PydanticValidationError as exc:
        raise ConfigurationError(f"Invalid configuration: {exc}") from exc
