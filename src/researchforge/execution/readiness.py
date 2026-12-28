"""Persistent execution readiness gate (WP4.1.19)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from pydantic import Field

from researchforge.core.models import DomainModel, utc_now


class ExecutionReadinessRecord(DomainModel):
    """Records verified sandbox controls tied to a specific image digest & policy."""

    image_id: str = Field(min_length=1)
    docker_version: str = Field(min_length=1)
    policy_version: str = Field(default="1.0.0")
    controls_verified: dict[str, bool] = Field(default_factory=dict)
    validated_at: datetime = Field(default_factory=utc_now)

    def is_ready_for(self, *, image_id: str, policy_version: str = "1.0.0") -> bool:
        mandatory = (
            "non_root",
            "readonly_rootfs",
            "network_disabled",
            "caps_dropped",
            "no_new_privileges",
            "no_docker_socket",
            "resource_limits",
            "timeout_cleanup",
        )
        if self.image_id != image_id or self.policy_version != policy_version:
            return False
        return all(self.controls_verified.get(key, False) for key in mandatory)


def save_readiness(path: Path, record: ExecutionReadinessRecord) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(record.model_dump_json(indent=2), encoding="utf-8")


def load_readiness(path: Path) -> ExecutionReadinessRecord | None:
    if not path.exists():
        return None
    try:
        return ExecutionReadinessRecord.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None
