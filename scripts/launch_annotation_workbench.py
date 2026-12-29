"""Launch the local ResearchForge AI Scientific Evidence Annotation Workbench."""

from __future__ import annotations

import argparse
import os
import tempfile
from pathlib import Path

from researchforge.annotation import run_workbench


def main() -> None:
    parser = argparse.ArgumentParser(description="Start local annotation workbench.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    root = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ResearchForgeAI"
    dataset = root / "phase10_2_4" / "verifier_dataset_v2" / "verifier_dataset_v2_train.jsonl"
    db_path = root / "data" / "researchforge.sqlite3"
    run_workbench(dataset_jsonl=dataset, db_path=db_path, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
