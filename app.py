"""Loads app_base.py (your original dashboard) with the new scoring rules applied."""
import hashlib
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

here = Path(__file__).resolve().parent
base, patch = here / "app_base.py", here / "patch_scoring.py"
key = hashlib.sha256(base.read_bytes() + patch.read_bytes()).hexdigest()[:12]
work = Path(tempfile.gettempdir()) / f"xau_{key}"
done = work / "ok"

if not done.exists():
    work.mkdir(exist_ok=True)
    shutil.copy(base, work / "app.py")
    result = subprocess.run([sys.executable, str(patch)], cwd=work, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout)
    done.touch()

runpy.run_path(str(work / "app.py"), run_name="__main__")
