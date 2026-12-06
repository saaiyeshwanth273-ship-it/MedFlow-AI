"""Security, privacy denylist, build-artefact, and git-metadata hygiene scanner."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DENYLIST = REPO_ROOT / ".local-privacy-denylist.txt"

_SKIP_DIRS = frozenset({".git", ".venv", "venv", "node_modules", "dist", "dist-package"})
_TEXT_EXTS = frozenset(
    {
        ".py",
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".json",
        ".css",
        ".html",
        ".md",
        ".yml",
        ".yaml",
        ".toml",
        ".txt",
        ".in",
        ".example",
        "",
    }
)

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("AWS_ACCESS_KEY", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("PRIVATE_KEY_PEM", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    (
        "GITHUB_TOKEN",
        re.compile(r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,}"),
    ),
    ("OPENAI_LIKE_KEY", re.compile(r"\bsk-[A-Za-z0-9]{24,}\b")),
    (
        "LOCAL_WINDOWS_USER_PATH",
        re.compile(r"[A-Za-z]:[\\/]Users[\\/][A-Za-z0-9 ._+-]+", re.IGNORECASE),
    ),
    ("LOCAL_POSIX_USER_PATH", re.compile(r"(?:/Users/|/home/)[A-Za-z0-9._-]+")),
)

_FORBIDDEN_ARTEFACT_DIRS = frozenset(
    {
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".hypothesis",
        "htmlcov",
        "coverage",
        "test-results",
        "playwright-report",
        "blob-report",
        ".vite",
    }
)
_FORBIDDEN_ARTEFACT_FILES = frozenset({".env", ".coverage", "coverage.xml"})
_FORBIDDEN_ARTEFACT_EXTS = frozenset(
    {".pyc", ".pyo", ".db", ".db-wal", ".db-shm", ".sqlite", ".tsbuildinfo"}
)


def _load_denylist(path: Path | None) -> list[str]:
    terms: list[str] = []
    if path and path.is_file():
        for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            clean = raw.strip()
            if clean and not clean.startswith("#"):
                terms.append(clean)
    return terms


def _scan_files(root: Path, denylist: list[str], check_artefacts: bool) -> list[str]:
    findings: list[str] = []
    lower_deny = [t.lower() for t in denylist]

    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root)
        if any(part in _SKIP_DIRS for part in rel_dir.parts):
            dirnames[:] = []
            continue

        if check_artefacts:
            for dname in list(dirnames):
                if dname in _FORBIDDEN_ARTEFACT_DIRS:
                    findings.append(f"[ARTEFACT_DIR] {(rel_dir / dname).as_posix()}")

        dirnames[:] = [
            d for d in dirnames if d not in _SKIP_DIRS and d not in _FORBIDDEN_ARTEFACT_DIRS
        ]

        for fname in filenames:
            fpath = Path(dirpath) / fname
            rel = fpath.relative_to(root).as_posix()
            if fname == ".local-privacy-denylist.txt":
                continue
            if (
                fname in _FORBIDDEN_ARTEFACT_FILES
                or fpath.suffix.lower() in _FORBIDDEN_ARTEFACT_EXTS
            ):
                if check_artefacts:
                    findings.append(f"[ARTEFACT_FILE] {rel}")
                continue
            if fpath.suffix.lower() not in _TEXT_EXTS and fname != "Makefile":
                continue
            if fpath.stat().st_size > 2_000_000:
                continue

            content = fpath.read_text(encoding="utf-8", errors="ignore")
            for lineno, line in enumerate(content.splitlines(), start=1):
                if "secret-scan:ignore" in line:
                    continue
                for rule_name, pattern in _SECRET_PATTERNS:
                    if pattern.search(line):
                        findings.append(f"[{rule_name}] {rel}:{lineno}")
                lower_line = line.lower()
                for idx, term in enumerate(lower_deny):
                    if term in lower_line:
                        findings.append(f"[PRIVACY_DENYLIST_HIT:{idx}] {rel}:{lineno}")
    return findings


def _scan_git_metadata(git_root: Path, denylist: list[str]) -> list[str]:
    findings: list[str] = []
    git_dir = git_root / ".git"
    if not git_dir.exists():
        return findings
    lower_deny = [t.lower() for t in denylist]

    git_config_file = git_dir / "config"
    if git_config_file.is_file():
        cfg_text = git_config_file.read_text(encoding="utf-8", errors="ignore")
        for lineno, line in enumerate(cfg_text.splitlines(), start=1):
            low = line.lower()
            if any(term in low for term in lower_deny):
                findings.append(f"[GIT_CONFIG_PRIVACY] .git/config:{lineno}")
            if re.match(r"^\s*email\s*=", low) and not low.strip().endswith(".example"):
                findings.append(f"[GIT_CONFIG_EMAIL] .git/config:{lineno} is not .example")

    log = subprocess.run(
        ["git", "log", "--format=%H|%an|%ae|%cn|%ce"],
        cwd=str(git_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if log.returncode == 0:
        for line in log.stdout.splitlines():
            low = line.lower()
            if any(term in low for term in lower_deny):
                commit_sha = line.split("|", 1)[0][:8]
                findings.append(f"[GIT_COMMIT_PRIVACY] Commit {commit_sha} matched denylist")
            parts = line.split("|")
            if len(parts) == 5 and (
                not parts[2].endswith(".example") or not parts[4].endswith(".example")
            ):
                findings.append(
                    f"[GIT_COMMIT_EMAIL] Commit {parts[0][:8]} uses non-placeholder email"
                )
    return findings


def main() -> None:
    """Run secret, privacy denylist, build-artefact, and git-metadata checks."""
    parser = argparse.ArgumentParser(description="MedFlow AI secret and hygiene scanner")
    parser.add_argument(
        "--root",
        type=Path,
        default=REPO_ROOT,
        help="Directory to scan (defaults to repository root).",
    )
    parser.add_argument(
        "--git-root",
        type=Path,
        default=None,
        help="Optional git repository root whose .git/config and git log should also be scanned.",
    )
    parser.add_argument(
        "--denylist",
        type=Path,
        default=None,
        help="Optional local uncommitted privacy denylist file (one term per line).",
    )
    parser.add_argument(
        "--check-artefacts",
        action="store_true",
        help="Also fail if .pyc, __pycache__, .coverage, caches, .env, or *.db files exist.",
    )
    args = parser.parse_args()

    scan_root = args.root.resolve()
    git_root = (args.git_root or scan_root).resolve()
    env_path = os.environ.get("MEDFLOW_PRIVACY_DENYLIST", "").strip()
    denylist_path = args.denylist or (Path(env_path) if env_path else DEFAULT_DENYLIST)
    terms = _load_denylist(denylist_path)

    file_findings = _scan_files(scan_root, terms, check_artefacts=args.check_artefacts)
    git_findings = _scan_git_metadata(git_root, terms)
    findings = file_findings + git_findings

    print(
        f"[secret_scan] Root: {scan_root.name} | Denylist terms: {len(terms)} | "
        f"Artefact check: {args.check_artefacts} | "
        f"File findings: {len(file_findings)} | Git findings: {len(git_findings)}"
    )
    for item in findings:
        print(f"  - {item}")

    if findings:
        sys.exit(1)
    print("[secret_scan] PASS: 0 secrets, local paths, privacy hits, or metadata leaks found.")


if __name__ == "__main__":
    main()
