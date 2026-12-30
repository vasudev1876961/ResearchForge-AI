"""Launch the local ResearchForge AI full-stack platform (http://127.0.0.1:8000)."""

from __future__ import annotations

import argparse

from researchforge.api import run_platform_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Start ResearchForge AI web platform.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    run_platform_server(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
