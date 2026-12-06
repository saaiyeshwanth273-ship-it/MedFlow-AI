"""Cross-platform task runner for MedFlow AI (Python stdlib only).

Provides deterministic setup, seeding, building, running, testing, linting,
security scanning, benchmarking, and cleanup across Windows, macOS, and Linux.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
FRONTEND_DIR = ROOT / "frontend"
VENV_DIR = ROOT / ".venv"


def venv_python() -> Path:
    """Return the path to the virtualenv Python interpreter for this OS."""
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def npm_exe() -> str:
    """Return the platform-appropriate npm executable name."""
    return "npm.cmd" if os.name == "nt" else "npm"


def run_cmd(cmd: list[str], cwd: Path = ROOT, env: dict[str, str] | None = None) -> None:
    """Execute a subprocess command and exit on non-zero return code."""
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    print(f"[tasks] Running: {' '.join(cmd)} (cwd={cwd.relative_to(ROOT) if cwd != ROOT else '.'})")
    result = subprocess.run(cmd, cwd=str(cwd), env=merged_env, check=False)
    if result.returncode != 0:
        sys.exit(result.returncode)


def ensure_venv() -> Path:
    """Create the local virtual environment if it does not yet exist."""
    py = venv_python()
    if not py.exists():
        run_cmd([sys.executable, "-m", "venv", str(VENV_DIR)])
    return py


def task_setup(_args: argparse.Namespace) -> None:
    """Install pinned backend and frontend dependencies into isolated environments."""
    py = ensure_venv()
    run_cmd([str(py), "-m", "pip", "install", "--upgrade", "pip"])
    run_cmd([str(py), "-m", "pip", "install", "-r", str(BACKEND_DIR / "requirements.txt")])
    dev_req = BACKEND_DIR / "requirements-dev.txt"
    if dev_req.exists():
        run_cmd([str(py), "-m", "pip", "install", "-r", str(dev_req)])
    pkg_lock = FRONTEND_DIR / "package-lock.json"
    if pkg_lock.exists():
        run_cmd([npm_exe(), "ci"], cwd=FRONTEND_DIR)
    elif (FRONTEND_DIR / "package.json").exists():
        run_cmd([npm_exe(), "install"], cwd=FRONTEND_DIR)


def task_seed(_args: argparse.Namespace) -> None:
    """Seed the deterministic main and A/B/C demo scenarios into SQLite."""
    py = venv_python()
    if not py.exists():
        sys.exit("Virtualenv missing. Run `python3 scripts/tasks.py setup` first.")
    run_cmd([str(py), str(ROOT / "scripts" / "seed.py")])


def task_build_frontend(_args: argparse.Namespace) -> None:
    """Build the production Vite SPA bundle served by FastAPI."""
    if not (FRONTEND_DIR / "package.json").exists():
        sys.exit("Frontend not initialized yet.")
    run_cmd([npm_exe(), "run", "build"], cwd=FRONTEND_DIR)


def task_run(args: argparse.Namespace) -> None:
    """Run FastAPI serving both the REST API and the built frontend SPA."""
    py = venv_python()
    if not py.exists():
        sys.exit("Virtualenv missing. Run `python3 scripts/tasks.py setup` first.")
    dist_index = FRONTEND_DIR / "dist" / "index.html"
    if not dist_index.exists() and (FRONTEND_DIR / "package.json").exists():
        task_build_frontend(args)
    host = os.environ.get("HOST", "127.0.0.1")
    port = os.environ.get("PORT", "8000")
    env = {"PYTHONPATH": str(BACKEND_DIR)}
    run_cmd(
        [
            str(py),
            "-m",
            "uvicorn",
            "app.main:create_app",
            "--factory",
            "--host",
            host,
            "--port",
            port,
        ],
        cwd=ROOT,
        env=env,
    )


def task_lint(_args: argparse.Namespace) -> None:
    """Run ruff format/lint, mypy strict domain checks, eslint, and tsc."""
    py = venv_python()
    cfg = str(BACKEND_DIR / "pyproject.toml")
    run_cmd(
        [
            str(py),
            "-m",
            "ruff",
            "format",
            "--config",
            cfg,
            "--check",
            "backend/app",
            "tests",
            "scripts",
        ]
    )
    run_cmd([str(py), "-m", "ruff", "check", "--config", cfg, "backend/app", "tests", "scripts"])
    run_cmd([str(py), "-m", "mypy", "--config-file", cfg, "app"], cwd=BACKEND_DIR)
    if (FRONTEND_DIR / "package.json").exists():
        run_cmd([npm_exe(), "run", "lint"], cwd=FRONTEND_DIR)
        run_cmd([npm_exe(), "run", "typecheck"], cwd=FRONTEND_DIR)


def task_test(_args: argparse.Namespace) -> None:
    """Run backend pytest with coverage, contrast check, and frontend tests."""
    py = venv_python()
    cfg = str(BACKEND_DIR / "pyproject.toml")
    run_cmd(
        [
            str(py),
            "-m",
            "pytest",
            "-c",
            cfg,
            "--cov=app",
            "--cov-report=term-missing",
        ],
        cwd=BACKEND_DIR,
    )
    contrast_script = ROOT / "scripts" / "check_contrast.py"
    if contrast_script.exists() and (FRONTEND_DIR / "src" / "styles" / "tokens.css").exists():
        run_cmd([str(py), str(contrast_script)])
    if (FRONTEND_DIR / "package.json").exists():
        run_cmd([npm_exe(), "run", "test:coverage"], cwd=FRONTEND_DIR)


def task_security(_args: argparse.Namespace) -> None:
    """Run bandit, pip-audit, npm audit, and local secret/hygiene scanner."""
    py = venv_python()
    run_cmd([str(py), "-m", "bandit", "-r", "backend/app", "-ll", "-q"])
    run_cmd([str(py), "-m", "pip_audit", "-r", str(BACKEND_DIR / "requirements.txt")])
    if (FRONTEND_DIR / "package-lock.json").exists():
        run_cmd([npm_exe(), "audit", "--audit-level=moderate"], cwd=FRONTEND_DIR)
    secret_script = ROOT / "scripts" / "secret_scan.py"
    if secret_script.exists():
        run_cmd([str(py), str(secret_script)])


def task_benchmark(_args: argparse.Namespace) -> None:
    """Run the measured analytics and API latency benchmark script."""
    py = venv_python()
    run_cmd([str(py), str(ROOT / "scripts" / "benchmark.py")])


def task_clean(_args: argparse.Namespace) -> None:
    """Remove caches, bytecode, coverage outputs, and build artefacts."""
    dir_patterns = [
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".hypothesis",
        "htmlcov",
    ]
    for pattern in dir_patterns:
        for path in ROOT.rglob(pattern):
            if ".venv" in path.parts or "node_modules" in path.parts:
                continue
            shutil.rmtree(path, ignore_errors=True)
    file_patterns = [".coverage", "coverage.xml", "*.pyc", "*.pyo"]
    for pattern in file_patterns:
        for path in ROOT.rglob(pattern):
            if ".venv" in path.parts or "node_modules" in path.parts:
                continue
            path.unlink(missing_ok=True)
    for rel in [
        "frontend/coverage",
        "frontend/test-results",
        "frontend/playwright-report",
        "frontend/dist",
    ]:
        target = ROOT / rel
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
    data_dir = ROOT / "data"
    if data_dir.is_dir():
        for db_file in data_dir.glob("*.db*"):
            db_file.unlink(missing_ok=True)
    print("[tasks] Cleaned caches, bytecode, coverage, build, and local DB artefacts.")


def main() -> None:
    """CLI entrypoint for MedFlow AI task runner."""
    parser = argparse.ArgumentParser(description="MedFlow AI cross-platform task runner")
    sub = parser.add_subparsers(dest="command", required=True)
    handlers = {
        "setup": task_setup,
        "seed": task_seed,
        "build-frontend": task_build_frontend,
        "run": task_run,
        "lint": task_lint,
        "test": task_test,
        "security": task_security,
        "benchmark": task_benchmark,
        "clean": task_clean,
    }
    for name, fn in handlers.items():
        sp = sub.add_parser(name, help=fn.__doc__)
        sp.set_defaults(func=fn)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
