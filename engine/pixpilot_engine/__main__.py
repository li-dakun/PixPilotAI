"""引擎入口：python -m pixpilot_engine --port <p> --data-dir <dir>

由 Electron 主进程 spawn。仅监听 127.0.0.1。
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .app import create_app
from .config import APP_NAME, Settings
from .context import build_context
from .domain.scanning import HAS_HEIF, HAS_RAWPY


def main() -> None:
    ap = argparse.ArgumentParser(prog="pixpilot_engine")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--data-dir", required=True)
    args = ap.parse_args()

    settings = Settings(data_dir=Path(args.data_dir), port=args.port)
    build_context(settings)
    app = create_app()

    import uvicorn

    print(
        f"[engine] {APP_NAME} listening on 127.0.0.1:{args.port} " f"rawpy={HAS_RAWPY} heif={HAS_HEIF}",
        flush=True,
    )
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
