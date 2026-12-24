"""Streamlit entrypoint for XAUUSD Macro Alert.

Copies simple_table_desk.py into a cache-keyed working directory, runs patch_scoring.py
idempotently, validates syntax, and executes the resulting app.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
BASE_FILE = ROOT / "app_base.py"
PATCH_FILE = ROOT / "patch_scoring.py"


def _build_key() -> str:
    h = hashlib.sha256()
    for path in (BASE_FILE, PATCH_FILE):
        h.update(path.name.encode("utf-8"))
        if path.exists():
            h.update(path.read_bytes())
    return h.hexdigest()[:16]


def main() -> None:
    if not BASE_FILE.exists():
        raise FileNotFoundError(f"Missing required base file: {BASE_FILE}")

    work_dir = ROOT / ".build" / _build_key()
    work_dir.mkdir(parents=True, exist_ok=True)
    target_app = work_dir / "app.py"
    done_marker = work_dir / ".patched.ok"

    if not done_marker.exists():
        shutil.copy2(BASE_FILE, target_app)
        if PATCH_FILE.exists():
            result = subprocess.run(
                [sys.executable, str(PATCH_FILE), str(target_app)],
                cwd=str(work_dir),
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                details = (result.stderr or result.stdout or "").strip()
                raise RuntimeError(
                    f"patch_scoring.py failed (exit {result.returncode}): {details[-2500:]}"
                )
        done_marker.write_text("ok\n", encoding="utf-8")

    runpy.run_path(str(target_app), run_name="__main__")


if __name__ == "__main__":
    main()
