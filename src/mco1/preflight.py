import shutil
import subprocess
import sys
import time
from pathlib import Path

from mco1 import console

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"

PYTHON_STEPS = [
    ("Lint", ["uv", "run", "ruff", "check", "."]),
    ("Format", ["uv", "run", "ruff", "format", "--check", "."]),
    ("Types", ["uv", "run", "pyright"]),
    ("Tests", ["uv", "run", "pytest", "-q"]),
]
WEB_STEPS = [
    ("Web types", ["bun", "run", "check"]),
    ("Web build", ["bun", "run", "build"]),
]


def run_step(label: str, command: list[str], cwd: Path) -> bool:
    started = time.perf_counter()
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
    elapsed = time.perf_counter() - started
    if result.returncode == 0:
        console.success(label, elapsed)
        return True
    console.failure(f"{label} failed ({' '.join(command)})")
    console.emit((result.stdout + result.stderr).rstrip())
    return False


def main() -> int:
    console.banner("MCO1 preflight", "the same checks CI runs")
    if shutil.which("bun") is None:
        console.failure("bun is not installed, so the web checks cannot run")
        return 1
    steps = [(label, command, ROOT) for label, command in PYTHON_STEPS]
    steps += [(label, command, WEB) for label, command in WEB_STEPS]
    failed = [
        label for label, command, cwd in steps if not run_step(label, command, cwd)
    ]
    if failed:
        console.failure(f"preflight failed: {', '.join(failed)}")
        return 1
    console.success("preflight passed, safe to push")
    return 0


if __name__ == "__main__":
    sys.exit(main())
