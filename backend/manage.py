"""LocalSong maintenance CLI (no server needed).

    python backend/manage.py init      create the database and folders
    python backend/manage.py verify    check the installation end to end
    python backend/manage.py doctor    detailed environment report
    python backend/manage.py models    list installed checkpoints
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from localsong import __version__, db, hardware  # noqa: E402
from localsong.config import CONFIG  # noqa: E402
from localsong.paths import build_layout  # noqa: E402


def cmd_init() -> int:
    layout = build_layout(CONFIG.data_dir, CONFIG.models_dir).ensure()
    db.configure(layout)
    db.init_db()
    print(f"[ok] database  {layout.database}")
    print(f"[ok] music     {layout.music}")
    print(f"[ok] models    {layout.models}")
    print(f"[ok] logs      {layout.logs}")
    return 0


def _status_line(ok: bool, label: str, detail: str = "") -> str:
    return f"  {'[ok]  ' if ok else '[warn]'} {label}{f'  {detail}' if detail else ''}"


def cmd_verify() -> int:
    problems = 0
    print(f"LocalSong {__version__}\n")

    print("Python")
    ok = sys.version_info >= (3, 10)
    print(_status_line(ok, f"Python {sys.version.split()[0]}", "" if ok else "needs 3.10+"))
    problems += 0 if ok else 1

    print("\nCore packages")
    for module in ("fastapi", "uvicorn", "sqlalchemy", "pydantic", "soundfile", "numpy"):
        present = importlib.util.find_spec(module) is not None
        print(_status_line(present, module))
        problems += 0 if present else 1

    print("\nStorage")
    layout = build_layout(CONFIG.data_dir, CONFIG.models_dir)
    try:
        layout.ensure()
        probe = layout.data / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        print(_status_line(True, str(layout.data)))
    except OSError as exc:
        print(_status_line(False, str(layout.data), str(exc)))
        problems += 1

    free = shutil.disk_usage(layout.models).free / 1024**3
    print(_status_line(free > 5, f"models folder {layout.models}", f"{free:.0f} GB free"))

    print("\nDatabase")
    try:
        db.configure(layout)
        db.init_db()
        print(_status_line(True, str(layout.database)))
    except Exception as exc:  # noqa: BLE001
        print(_status_line(False, "database", str(exc)))
        problems += 1

    print("\nAudio tooling")
    print(_status_line(True, "soundfile/libsndfile"))
    ffmpeg = hardware.find_ffmpeg()
    print(
        _status_line(
            bool(ffmpeg),
            "FFmpeg",
            ffmpeg or "missing - MP3/FLAC conversion and trimming are unavailable",
        )
    )

    print("\nHardware")
    detected = hardware.detect()
    print(f"  CPU      {detected.cpu_name} ({detected.logical_cores} threads)")
    print(f"  RAM      {detected.ram_total_gb} GB ({detected.ram_available_gb} GB free)")
    print(f"  GPU      {detected.gpus[0].name if detected.gpus else 'none'}")
    print(f"  Device   {detected.recommended_device}")

    print("\nAI backends")
    packages = hardware.backend_packages()
    for name, present in packages.items():
        print(_status_line(present, name))

    print("\nInstalled models")
    from localsong.downloader import model_installed
    from localsong.registry import SPECS

    any_installed = False
    for spec in SPECS:
        if model_installed(layout, spec):
            any_installed = True
            print(f"  [ok]   {spec.display_name}")
    if not any_installed:
        print("  [warn] no checkpoints installed yet - open the Models page")

    print("\nInterface")
    index = Path(__file__).resolve().parent.parent / "frontend" / "dist" / "index.html"
    print(_status_line(index.is_file(), "frontend build", str(index) if index.is_file() else "run npm --prefix frontend run build"))

    print("\nResult:", "installation looks good" if problems == 0 else f"{problems} problem(s) found")
    return 0 if problems == 0 else 1


def cmd_doctor() -> int:
    print(json.dumps(hardware.detect().to_dict(), indent=2))
    print("\nPackages:")
    print(json.dumps(hardware.backend_packages(), indent=2))
    print("\nPaths:")
    layout = build_layout(CONFIG.data_dir, CONFIG.models_dir)
    print(f"  data   {layout.data}")
    print(f"  models {layout.models}")
    print(f"  ffmpeg {hardware.find_ffmpeg()}")
    return 0


def cmd_models() -> int:
    layout = build_layout(CONFIG.data_dir, CONFIG.models_dir)
    db.configure(layout)
    from localsong.downloader import installed_size, model_installed
    from localsong.manager import ModelManager
    from localsong.registry import SPECS

    manager = ModelManager(layout)
    db.init_db()
    for spec in SPECS:
        installed = model_installed(layout, spec)
        compatibility, reason = manager.compatibility(spec)
        size = installed_size(layout, spec) if installed else 0
        print(
            f"{'*' if installed else ' '} {spec.id:26} {spec.family_label:12} "
            f"{size / 1024**3:6.1f} GB  {compatibility:15} {reason if not installed else ''}"
        )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="LocalSong maintenance")
    parser.add_argument(
        "command", choices=["init", "verify", "doctor", "models"], nargs="?", default="verify"
    )
    args = parser.parse_args()
    return {
        "init": cmd_init,
        "verify": cmd_verify,
        "doctor": cmd_doctor,
        "models": cmd_models,
    }[args.command]()


if __name__ == "__main__":
    raise SystemExit(main())
