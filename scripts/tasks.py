"""Cross-platform task runner for MedFlow AI (Python stdlib only).

Provides deterministic setup, seeding, building, running, testing, E2E Playwright,
linting, security scanning, benchmarking, git-archive packaging, and cleanup across
Windows, macOS, and Linux.
"""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
FRONTEND_DIR = ROOT / "frontend"
VENV_DIR = ROOT / ".venv"


def venv_python() -> Path:
    """Return the active virtualenv interpreter, or the repo .venv Python path."""
    if sys.prefix != sys.base_prefix:
        return Path(sys.executable)
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def npm_exe() -> str:
    """Return the platform-appropriate npm executable name."""
    return "npm.cmd" if os.name == "nt" else "npm"


def npx_exe() -> str:
    """Return the platform-appropriate npx executable name."""
    return "npx.cmd" if os.name == "nt" else "npx"


def run_cmd(cmd: list[str], cwd: Path = ROOT, env: dict[str, str] | None = None) -> None:
    """Execute a subprocess command and exit on non-zero return code."""
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    rel = cwd.relative_to(ROOT) if cwd != ROOT and cwd.is_relative_to(ROOT) else "."
    print(f"[tasks] Running: {' '.join(cmd)} (cwd={rel})")
    result = subprocess.run(cmd, cwd=str(cwd), env=merged_env, check=False)
    if result.returncode != 0:
        sys.exit(result.returncode)


def ensure_venv() -> Path:
    """Create the local virtual environment using sys.executable if not already in a venv."""
    py = venv_python()
    if not py.exists():
        run_cmd([sys.executable, "-m", "venv", str(VENV_DIR)])
    return py


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_health(url: str, timeout_s: float = 25.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2.0) as resp:  # noqa: S310 - loopback URL
                if resp.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(0.25)
    sys.exit(f"[tasks] Server did not become healthy at {url} within {timeout_s}s.")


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
        sys.exit("Virtualenv missing. Run `python scripts/tasks.py setup` first.")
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
        sys.exit("Virtualenv missing. Run `python scripts/tasks.py setup` first.")
    dist_index = FRONTEND_DIR / "dist" / "index.html"
    if not dist_index.exists() and (FRONTEND_DIR / "package.json").exists():
        task_build_frontend(args)
    host = os.environ.get("HOST", "127.0.0.1")
    port = os.environ.get("PORT", "8000")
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
        env={"PYTHONPATH": str(BACKEND_DIR)},
    )


def task_e2e(args: argparse.Namespace) -> None:
    """Seed a temp DB, launch single-origin FastAPI, run Playwright E2E/axe, tear down."""
    py = venv_python()
    if not py.exists():
        sys.exit("Virtualenv missing. Run `python scripts/tasks.py setup` first.")
    dist_index = FRONTEND_DIR / "dist" / "index.html"
    if not dist_index.exists():
        task_build_frontend(args)

    port = _pick_free_port()
    base_url = f"http://127.0.0.1:{port}"
    ephemeral_pw = secrets.token_urlsafe(18)
    ephemeral_jwt = secrets.token_urlsafe(48)

    with tempfile.TemporaryDirectory(prefix="medflow_e2e_", ignore_cleanup_errors=True) as tmp_dir:
        db_url = f"sqlite:///{(Path(tmp_dir) / 'medflow_e2e.db').as_posix()}"
        common_env = os.environ.copy()
        common_env.update(
            {
                "DATABASE_URL": db_url,
                "JWT_SECRET_KEY": ephemeral_jwt,
                "SEED_OFFICER1_PASSWORD": ephemeral_pw,
                "PYTHONPATH": str(BACKEND_DIR),
            }
        )
        run_cmd([str(py), str(ROOT / "scripts" / "seed.py")], cwd=ROOT, env=common_env)

        server = subprocess.Popen(
            [
                str(py),
                "-m",
                "uvicorn",
                "app.main:create_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=str(ROOT),
            env=common_env,
        )
        try:
            _wait_for_health(f"{base_url}/api/v1/health")
            pw_env = {
                "MEDFLOW_E2E_URL": base_url,
                "MEDFLOW_E2E_USER": "officer_1",
                "MEDFLOW_E2E_PASSWORD": ephemeral_pw,
            }
            run_cmd([npx_exe(), "playwright", "test"], cwd=FRONTEND_DIR, env=pw_env)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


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
    """Run backend pytest (-W error) with coverage, contrast check, and frontend tests."""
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


def task_package(_args: argparse.Namespace) -> None:
    """Build a clean submission zip with git archive and scan extracted contents."""
    py = venv_python() if venv_python().exists() else Path(sys.executable)
    out_dir = ROOT / "dist-package"
    out_dir.mkdir(parents=True, exist_ok=True)
    archive_path = out_dir / "medflow-ai-submission.zip"
    run_cmd(["git", "archive", "--format=zip", f"--output={archive_path}", "HEAD"])

    with tempfile.TemporaryDirectory(prefix="medflow_pkg_scan_") as tmp_dir:
        extracted = Path(tmp_dir)
        with zipfile.ZipFile(archive_path, "r") as zf:
            file_count = len(zf.namelist())
            zf.extractall(extracted)
        run_cmd(
            [
                str(py),
                str(ROOT / "scripts" / "secret_scan.py"),
                "--root",
                str(extracted),
                "--git-root",
                str(ROOT),
                "--check-artefacts",
            ]
        )
    print(
        f"[tasks] Packaged {file_count} clean tracked entries -> {archive_path.relative_to(ROOT)}"
    )


def task_clean(_args: argparse.Namespace) -> None:
    """Remove caches, bytecode, coverage outputs, and build artefacts."""
    dir_patterns = [
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".hypothesis",
        "htmlcov",
        ".vite",
    ]
    for pattern in dir_patterns:
        for path in ROOT.rglob(pattern):
            if ".venv" in path.parts or "node_modules" in path.parts:
                continue
            shutil.rmtree(path, ignore_errors=True)
    file_patterns = [".coverage", "coverage.xml", "*.pyc", "*.pyo", "*.tsbuildinfo"]
    for pattern in file_patterns:
        for path in ROOT.rglob(pattern):
            if ".venv" in path.parts or "node_modules" in path.parts:
                continue
            path.unlink(missing_ok=True)
    for rel in [
        "frontend/coverage",
        "frontend/test-results",
        "frontend/playwright-report",
        "frontend/blob-report",
        "frontend/dist",
        "dist-package",
    ]:
        target = ROOT / rel
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
    data_dir = ROOT / "data"
    if data_dir.is_dir():
        for db_file in data_dir.glob("*.db*"):
            db_file.unlink(missing_ok=True)
    print("[tasks] Cleaned caches, bytecode, coverage, build, package, and local DB artefacts.")


def main() -> None:
    """CLI entrypoint for MedFlow AI task runner."""
    parser = argparse.ArgumentParser(description="MedFlow AI cross-platform task runner")
    sub = parser.add_subparsers(dest="command", required=True)
    handlers = {
        "setup": task_setup,
        "seed": task_seed,
        "build-frontend": task_build_frontend,
        "run": task_run,
        "e2e": task_e2e,
        "lint": task_lint,
        "test": task_test,
        "security": task_security,
        "benchmark": task_benchmark,
        "package": task_package,
        "clean": task_clean,
    }
    for name, fn in handlers.items():
        sp = sub.add_parser(name, help=fn.__doc__)
        sp.set_defaults(func=fn)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
