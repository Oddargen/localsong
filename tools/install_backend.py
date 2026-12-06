"""Install optional AI runtimes for LocalSong (command-line front end).

The app does the same thing from Settings → Backend packages; both run the
recipes in `backend/localsong/installer.py`, so the commands exist once.

    python tools/install_backend.py --check
    python tools/install_backend.py --backend torch
    python tools/install_backend.py --backend musicgen
    python tools/install_backend.py --backend acestep
    python tools/install_backend.py --backend heartmula
    python tools/install_backend.py --backend yue
    python tools/install_backend.py --backend llm
    python tools/install_backend.py --backend all --yes
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from localsong.installer import RECIPES, module_present, plan, run_command  # noqa: E402


def check() -> int:
    print(f"Python {sys.version.split()[0]}\n")
    for recipe in RECIPES.values():
        states = [module_present(module) for module in recipe.modules]
        mark = "ok  " if all(states) else "miss"
        print(f"  [{mark}] {recipe.label:<22} {recipe.description}")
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
        for command in plan(name):
            print(f"  $ {' '.join(command)}")
            if run_command(command, print) != 0:
                ok = False
                break

    print("\nResult:", "done" if ok else "finished with errors")
    print("Then restart LocalSong and download a checkpoint from the Models page.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
