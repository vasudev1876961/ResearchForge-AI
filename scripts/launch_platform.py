"""Launch ResearchForge AI Platform (FastAPI + Uvicorn serving React dist)."""

from __future__ import annotations

import argparse

from researchforge.api import run_platform_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Start ResearchForge AI web platform.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--legacy", action="store_true", help="Use stdlib fallback server.")
    args = parser.parse_args()

    if args.legacy:
        run_platform_server(host=args.host, port=args.port)
        return

    import uvicorn

    from researchforge.api.fastapi_app import create_fastapi_app

    app = create_fastapi_app()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
