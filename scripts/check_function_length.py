"""AST guard enforcing maximum physical function length across backend/app."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
APP_DIR = REPO_ROOT / "backend" / "app"
MAX_PHYSICAL_LINES = 40


def find_long_functions(
    root: Path = APP_DIR, max_lines: int = MAX_PHYSICAL_LINES
) -> list[tuple[str, str, int, int]]:
    """Return (relative_path, func_name, lineno, physical_lines) for functions over max_lines."""
    violations: list[tuple[str, str, int, int]] = []
    for py_file in sorted(root.rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        rel = py_file.relative_to(REPO_ROOT).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                end_line = node.end_lineno or node.lineno
                span = end_line - node.lineno + 1
                if span > max_lines:
                    violations.append((rel, node.name, node.lineno, span))
    return violations


def main() -> None:
    """Exit non-zero if any function in backend/app exceeds MAX_PHYSICAL_LINES physical lines."""
    violations = find_long_functions()
    checked = len(list(APP_DIR.rglob("*.py")))
    print(
        f"[func_length] Checked {checked} files in backend/app "
        f"(limit <= {MAX_PHYSICAL_LINES} physical lines): {len(violations)} violation(s)."
    )
    for rel, name, lineno, span in violations:
        print(f"  - {rel}:{lineno} {name} ({span} lines)")
    if violations:
        sys.exit(1)


if __name__ == "__main__":
    main()
