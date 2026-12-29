"""Dry-run portable Colab/Kaggle training package exporter (Phase 10.2.6).

Never uploads data, never includes secrets/DBs/Windows absolute paths.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent
_SECRET_RE = re.compile(r"(AKIA[0-9A-Z]{16}|sk-[a-zA-Z0-9]{20,}|ghp_[a-zA-Z0-9]{20,})")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_export_manifest() -> dict[str, object]:
    include_paths = [
        *sorted((_REPO / "notebooks").glob("*.ipynb")),
        _REPO / "docs" / "phase10_2_5" / "scibert_training_configuration.json",
        _REPO / "docs" / "phase10_2_5" / "deberta_training_configuration.json",
        _REPO / "src" / "researchforge" / "training" / "observability.py",
    ]
    files = []
    secret_hits = []
    for p in include_paths:
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        if _SECRET_RE.search(text):
            secret_hits.append(str(p.relative_to(_REPO)))
        files.append(
            {
                "relpath": p.relative_to(_REPO).as_posix(),
                "bytes": p.stat().st_size,
                "sha256": _sha256(p),
            }
        )
    return {
        "package_name": "researchforge_training",
        "mode": "dry_run",
        "files": files,
        "total_bytes": sum(int(f["bytes"]) for f in files),
        "secret_findings": secret_hits,
        "excluded": ["*.sqlite3", "*.joblib", "*.env", "private reports", "unreviewed data"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Portable GPU training package exporter.")
    parser.add_argument("--dry-run", action="store_true", default=True)
    args = parser.parse_args()
    _ = args.dry_run
    print(json.dumps(build_export_manifest(), indent=2))


if __name__ == "__main__":
    main()
