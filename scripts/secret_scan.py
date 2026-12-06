"""Security, privacy denylist, build-artefact, and git-metadata hygiene scanner."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DENYLIST = ROOT / ".local-privacy-denylist.txt"

_SKIP_DIRS = frozenset({".git", ".venv", "venv", "node_modules", "dist"})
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
    }
)
_FORBIDDEN_ARTEFACT_FILES = frozenset({".env", ".coverage", "coverage.xml"})
_FORBIDDEN_ARTEFACT_EXTS = frozenset({".pyc", ".pyo", ".db", ".db-wal", ".db-shm", ".sqlite"})


def _load_denylist(path: Path | None) -> list[str]:
    terms: list[str] = []
    if path and path.is_file():
        for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            clean = raw.strip()
            if clean and not clean.startswith("#"):
                terms.append(clean)
    return terms


def _scan_files(denylist: list[str], check_artefacts: bool) -> list[str]:
    findings: list[str] = []
    lower_deny = [t.lower() for t in denylist]

    for dirpath, dirnames, filenames in os.walk(ROOT):
        rel_dir = Path(dirpath).relative_to(ROOT)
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
            rel = fpath.relative_to(ROOT).as_posix()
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


def _scan_git_metadata(denylist: list[str]) -> list[str]:
    findings: list[str] = []
    if not (ROOT / ".git").exists():
        return findings
    lower_deny = [t.lower() for t in denylist]

    cfg = subprocess.run(
        ["git", "config", "--local", "--list"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if cfg.returncode == 0:
        for line in cfg.stdout.splitlines():
            low = line.lower()
            if any(term in low for term in lower_deny):
                findings.append("[GIT_CONFIG_PRIVACY] Local git config matches privacy denylist")
            if low.startswith("user.email=") and not low.endswith(".example"):
                findings.append(
                    "[GIT_CONFIG_EMAIL] Local git user.email is not a .example placeholder"
                )

    log = subprocess.run(
        ["git", "log", "--format=%H|%an|%ae|%cn|%ce"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if log.returncode == 0:
        for line in log.stdout.splitlines():
            low = line.lower()
            if any(term in low for term in lower_deny):
                commit_sha = line.split("|", 1)[0][:8]
                findings.append(
                    f"[GIT_COMMIT_PRIVACY] Commit {commit_sha} matches privacy denylist"
                )
    return findings


def main() -> None:
    """Run secret, privacy denylist, build-artefact, and git-metadata checks."""
    parser = argparse.ArgumentParser(description="MedFlow AI secret and hygiene scanner")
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

    env_path = os.environ.get("MEDFLOW_PRIVACY_DENYLIST", "").strip()
    denylist_path = args.denylist or (Path(env_path) if env_path else DEFAULT_DENYLIST)
    terms = _load_denylist(denylist_path)

    findings = _scan_files(terms, check_artefacts=args.check_artefacts)
    findings.extend(_scan_git_metadata(terms))

    print(
        f"[secret_scan] Denylist terms loaded: {len(terms)} | "
        f"Artefact check: {args.check_artefacts} | Findings: {len(findings)}"
    )
    for item in findings:
        print(f"  - {item}")

    if findings:
        sys.exit(1)
    print("[secret_scan] PASS: No secrets, local paths, privacy hits, or metadata leaks found.")


if __name__ == "__main__":
    main()
