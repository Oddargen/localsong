"""Install optional AI runtimes for LocalSong (command-line front end).

The app does the same thing from Settings → Backend packages; both run the
recipes in `backend/localsong/installer.py`, so the commands exist once.

    python tools/install_backend.py --check
    python tools/install_backend.py --backend torch
    python tools/install_backend.py --backend acestep
    python tools/install_backend.py --backend acestep_cpp
    python tools/install_backend.py --backend audiocpp
    python tools/install_backend.py --backend sa3_cpp
    python tools/install_backend.py --backend all --yes
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from localsong.installer import (  # noqa: E402
    RECIPES,
    Download,
    InstallUnavailable,
    download_and_extract,
    plan,
    recipe_installed,
    run_command,
)


def check() -> int:
    print(f"Python {sys.version.split()[0]}\n")
    for recipe in RECIPES.values():
        mark = "ok  " if recipe_installed(recipe) else "miss"
        kind = "native" if recipe.native else "python"
        print(f"  [{mark}] {recipe.label:<34} ({kind}) {recipe.description}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Install LocalSong AI backends")
    parser.add_argument("--check", action="store_true", help="report what is installed")
    parser.add_argument("--backend", choices=[*RECIPES, "all"], help="backend to install")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    args = parser.parse_args()

    if args.check or not args.backend:
        return check()

    targets = list(RECIPES) if args.backend == "all" else [args.backend]
    print("LocalSong will install:\n")
    for name in targets:
        print(f"  * {RECIPES[name].description}")
    print("\nThis needs internet access once. Model weights are NOT downloaded here.\n")
    if not args.yes:
        if input("Continue? [y/N] ").strip().lower() not in {"y", "yes"}:
            print("Cancelled.")
            return 1

    ok = True
    for name in targets:
        print(f"\n== {name} ==")
        try:
            steps = plan(name)
        except InstallUnavailable as error:
            print(f"  !! {error}")
            ok = False
            continue
        for step in steps:
            print(f"  $ {step.describe()}")
            if isinstance(step, Download):
                code = download_and_extract(step.url, step.dest, print)
            else:
                code = run_command(step.argv, print)
            if code != 0:
                ok = False
                break

    print("\nResult:", "done" if ok else "finished with errors")
    print("Then restart LocalSong and download a checkpoint from the Models page.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
