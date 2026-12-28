"""Canonical filesystem path validation and traversal guards (WP1.13).

NOTE: Application-level path validation is defense-in-depth, NOT an operating-system
sandbox. Untrusted code execution remains prohibited during Phase 1.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from researchforge.core.errors import PathSecurityError

_WINDOWS_DRIVE_ABS_RE = re.compile(r"^[A-Za-z]:[\\/]")
_WINDOWS_DRIVE_REL_RE = re.compile(r"^[A-Za-z]:(?![\\/])")
_UNC_PREFIX_RE = re.compile(r"^(?:\\\\|//|\\\\\?\\|//\?/)")


def _reject_unsafe_syntax(raw: str) -> None:
    if "\x00" in raw:
        raise PathSecurityError("Path contains null byte.")
    if not raw.strip():
        raise PathSecurityError("Path must not be empty.")
    if _UNC_PREFIX_RE.match(raw):
        raise PathSecurityError(f"UNC or extended-length paths are not permitted: {raw!r}")
    if _WINDOWS_DRIVE_REL_RE.match(raw):
        raise PathSecurityError(f"Drive-relative Windows paths are not permitted: {raw!r}")


def validate_safe_relative_name(name: str) -> str:
    """Validate a single path segment (no separators, traversal, or drive prefixes)."""
    _reject_unsafe_syntax(name)
    if name in {".", ".."}:
        raise PathSecurityError(f"Relative traversal segment is not permitted: {name!r}")
    if "/" in name or "\\" in name or _WINDOWS_DRIVE_ABS_RE.match(name):
        raise PathSecurityError(f"Path separators or drive prefixes not permitted: {name!r}")
    return name


def _check_symlink_components(base: Path, candidate: Path) -> None:
    """Reject symlink or junction components inside candidate under base."""
    current = base
    try:
        rel_parts = candidate.relative_to(base).parts
    except ValueError:
        return
    for part in rel_parts:
        current = current / part
        if current.is_symlink():
            raise PathSecurityError(f"Symlink component is not permitted: {current}")
        is_junction = getattr(current, "is_junction", None)
        if callable(is_junction) and is_junction():
            raise PathSecurityError(f"Junction component is not permitted: {current}")


def resolve_within_root(
    root: Path,
    user_path: str | Path,
    *,
    allow_absolute_inside_root: bool = False,
    reject_symlinks: bool = True,
) -> Path:
    """Resolve `user_path` and verify it stays strictly within `root`."""
    raw = str(user_path)
    _reject_unsafe_syntax(raw)

    resolved_root = root.resolve(strict=False)
    is_win_abs = bool(_WINDOWS_DRIVE_ABS_RE.match(raw))
    raw_path = Path(raw)

    if (raw_path.is_absolute() or is_win_abs) and not allow_absolute_inside_root:
        raise PathSecurityError(f"Absolute paths are not permitted here: {raw!r}")

    # Normalize mixed separators before joining relative paths.
    if not raw_path.is_absolute() and not is_win_abs:
        normalized = raw.replace("\\", "/").replace("/", os.sep)
        joined = resolved_root / normalized
    else:
        joined = raw_path

    if reject_symlinks:
        _check_symlink_components(resolved_root, joined)

    resolved_target = joined.resolve(strict=False)
    try:
        resolved_target.relative_to(resolved_root)
    except ValueError as exc:
        raise PathSecurityError(f"Path escapes allowed root '{resolved_root}': {raw!r}") from exc

    return resolved_target


def validate_directory_root(path: Path) -> Path:
    """Validate a configured runtime root directory path."""
    raw = str(path)
    if "\x00" in raw or not raw.strip():
        raise PathSecurityError(f"Invalid runtime directory path: {raw!r}")
    if _WINDOWS_DRIVE_REL_RE.match(raw):
        raise PathSecurityError(f"Drive-relative runtime directory is not permitted: {raw!r}")
    return path.expanduser().resolve(strict=False)
