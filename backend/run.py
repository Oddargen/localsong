"""LocalSong backend entry point.

    python run.py                 # start on 127.0.0.1:8420
    python run.py --port 9000     # custom port
    python run.py --no-browser    # do not open the interface
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from localsong.config import CONFIG  # noqa: E402


def _open_browser(url: str) -> None:
    time.sleep(2.5)
    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001 - headless machines simply skip this
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="LocalSong backend")
    parser.add_argument("--host", default=CONFIG.host)
    parser.add_argument("--port", type=int, default=CONFIG.port)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--reload", action="store_true", help="developer auto-reload")
    args = parser.parse_args()

    import uvicorn

    url = f"http://{'127.0.0.1' if args.host in {'0.0.0.0', '127.0.0.1'} else args.host}:{args.port}"
    frontend_ready = (Path(__file__).resolve().parent.parent / "frontend" / "dist" / "index.html").is_file()
    print(f"\n  LocalSong -> {url}")
    if not frontend_ready:
        print("  Interface not built yet: run `npm --prefix frontend run build` first.")
    print("  Press Ctrl+C to stop.\n")

    if not args.no_browser and frontend_ready and not args.reload:
        threading.Thread(target=_open_browser, args=(url,), daemon=True).start()

    # PID file so stop.bat can shut down exactly this process and nothing else.
    data_dir = CONFIG.data_dir or (Path(__file__).resolve().parent.parent / "data")
    data_dir.mkdir(parents=True, exist_ok=True)
    pid_file = data_dir / "localsong.pid"
    pid_file.write_text(str(os.getpid()), encoding="utf-8")
    try:
        uvicorn.run(
            "localsong.main:app",
            host=args.host,
            port=args.port,
            reload=args.reload,
            log_level="info",
        )
    finally:
        try:
            if pid_file.read_text(encoding="utf-8").strip() == str(os.getpid()):
                pid_file.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    main()
