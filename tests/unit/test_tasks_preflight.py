"""Unit tests for scripts/tasks.py runtime preflight checks and function-length guard."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.check_function_length import find_long_functions
from scripts.tasks import check_node_version, check_python_version, node_satisfies_engines

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
@pytest.mark.parametrize("ver", [(3, 11, 0), (3, 12, 8), (3, 13, 14), (3, 14, 6)])
def test_preflight_accepts_python_311_and_newer(ver: tuple[int, int, int]) -> None:
    """Python 3.11+ passes the setup preflight check cleanly."""
    check_python_version(ver)


@pytest.mark.unit
def test_preflight_rejects_python_below_311_with_actionable_message() -> None:
    """Python < 3.11 exits with a clear message naming the minimum version."""
    with pytest.raises(SystemExit, match=r"Unsupported Python 3\.10\.14.*>= 3\.11"):
        check_python_version((3, 10, 14))


@pytest.mark.unit
@pytest.mark.parametrize(
    ("node_ver", "expected"),
    [
        ((20, 19, 0), False),
        ((22, 22, 1), False),
        ((22, 22, 2), True),
        ((22, 25, 0), True),
        ((23, 5, 0), False),
        ((24, 14, 9), False),
        ((24, 15, 0), True),
        ((25, 0, 0), False),
        ((26, 0, 0), True),
        ((26, 13, 0), True),
    ],
)
def test_node_engines_semver_matcher_matches_package_json_floor(
    node_ver: tuple[int, int, int], expected: bool
) -> None:
    """Semver matcher enforces ^22.22.2 || ^24.15.0 || >=26.0.0 accurately."""
    spec = "^22.22.2 || ^24.15.0 || >=26.0.0"
    assert node_satisfies_engines(node_ver, spec) is expected


@pytest.mark.unit
def test_preflight_rejects_unsupported_node_against_real_package_json() -> None:
    """Passing Node 20 against frontend/package.json exits with an actionable upgrade message."""
    pkg = REPO_ROOT / "frontend" / "package.json"
    check_node_version(pkg, node_version_output="v22.22.2")
    with pytest.raises(SystemExit, match=r"Unsupported Node\.js v20\.19\.0"):
        check_node_version(pkg, node_version_output="v20.19.0")


@pytest.mark.unit
def test_preflight_reports_missing_node_binary(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing node executable produces a clear install guidance message."""

    def _missing(*_args: object, **_kwargs: object) -> object:
        raise FileNotFoundError("node")

    monkeypatch.setattr("scripts.tasks.subprocess.run", _missing)
    with pytest.raises(SystemExit, match=r"Node\.js not found on PATH"):
        check_node_version(REPO_ROOT / "frontend" / "package.json")


@pytest.mark.unit
def test_backend_app_has_zero_functions_over_40_physical_lines() -> None:
    """AST function-length guard enforces <= 40 physical lines across all backend/app files."""
    assert find_long_functions() == []
