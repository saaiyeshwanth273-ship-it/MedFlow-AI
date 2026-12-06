"""Automated WCAG 2.2 AA contrast-ratio verifier for frontend/src/styles/tokens.css."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKENS_CSS = ROOT / "frontend" / "src" / "styles" / "tokens.css"

_HEX_VAR_RE = re.compile(r"(--[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;")

# Explicit foreground/background pairs used throughout MedFlow AI UI (fg, bg, min_ratio, label).
CONTRAST_PAIRS: tuple[tuple[str, str, float, str], ...] = (
    ("--color-text-primary", "--color-bg-page", 4.5, "Primary body text on page background"),
    ("--color-text-primary", "--color-bg-surface", 4.5, "Primary text on card surface"),
    ("--color-text-secondary", "--color-bg-page", 4.5, "Secondary text on page background"),
    ("--color-text-secondary", "--color-bg-surface", 4.5, "Secondary text on card surface"),
    ("--color-text-inverse", "--color-brand", 4.5, "Primary button text on brand background"),
    ("--color-text-inverse", "--color-brand-hover", 4.5, "Primary button hover text"),
    ("--color-text-inverse", "--color-nav-bg", 4.5, "Navigation link text on header/nav"),
    ("--color-link", "--color-bg-surface", 4.5, "Hyperlink text on card surface"),
    ("--color-risk-critical-fg", "--color-risk-critical-bg", 4.5, "CRITICAL badge text/bg"),
    ("--color-risk-high-fg", "--color-risk-high-bg", 4.5, "HIGH badge text/bg"),
    ("--color-risk-medium-fg", "--color-risk-medium-bg", 4.5, "MEDIUM badge text/bg"),
    ("--color-risk-low-fg", "--color-risk-low-bg", 4.5, "LOW badge text/bg"),
    ("--color-risk-unknown-fg", "--color-risk-unknown-bg", 4.5, "UNKNOWN badge text/bg"),
    ("--color-danger-fg", "--color-danger-bg", 4.5, "Error alert text/bg"),
    ("--color-success-fg", "--color-success-bg", 4.5, "Success alert text/bg"),
    (
        "--color-focus-ring",
        "--color-bg-surface",
        3.0,
        "Focus ring on card/dialog/input surface (WCAG 1.4.11)",
    ),
    (
        "--color-focus-ring",
        "--color-bg-page",
        3.0,
        "Focus ring on page background (WCAG 1.4.11)",
    ),
    (
        "--color-focus-ring",
        "--color-bg-subtle",
        3.0,
        "Focus ring on subtle/table-header surface (WCAG 1.4.11)",
    ),
    (
        "--color-focus-ring-inverse",
        "--color-nav-bg",
        3.0,
        "Inverse focus ring on dark header & primary nav (WCAG 1.4.11)",
    ),
    (
        "--color-focus-ring-inverse",
        "--color-brand",
        3.0,
        "Inverse focus ring on skip link & active nav brand bg (WCAG 1.4.11)",
    ),
    (
        "--color-focus-ring-inverse",
        "--color-brand-hover",
        3.0,
        "Inverse focus ring on dark brand hover surface (WCAG 1.4.11)",
    ),
    ("--color-border-strong", "--color-bg-surface", 3.0, "Input border on surface (WCAG 1.4.11)"),
    ("--color-chart-line", "--color-bg-surface", 3.0, "Chart primary line on surface"),
    ("--color-chart-stock", "--color-bg-surface", 3.0, "Chart stock line on surface"),
)


def _channel_luminance(byte_val: int) -> float:
    srgb = byte_val / 255.0
    return srgb / 12.92 if srgb <= 0.03928 else ((srgb + 0.055) / 1.055) ** 2.4


def _relative_luminance(hex_color: str) -> float:
    r = int(hex_color[1:3], 16)
    g = int(hex_color[3:5], 16)
    b = int(hex_color[5:7], 16)
    return (
        0.2126 * _channel_luminance(r)
        + 0.7152 * _channel_luminance(g)
        + 0.0722 * _channel_luminance(b)
    )


def contrast_ratio(hex1: str, hex2: str) -> float:
    """Compute exact WCAG 2.2 contrast ratio between two #RRGGBB colors."""
    l1 = _relative_luminance(hex1)
    l2 = _relative_luminance(hex2)
    lighter, darker = (l1, l2) if l1 >= l2 else (l2, l1)
    return (lighter + 0.05) / (darker + 0.05)


def main() -> None:
    """Parse tokens.css and verify every foreground/background token pair passes WCAG 2.2 AA."""
    if not TOKENS_CSS.is_file():
        sys.exit(f"[contrast] Missing {TOKENS_CSS.relative_to(ROOT)}")

    tokens: dict[str, str] = {}
    for match in _HEX_VAR_RE.finditer(TOKENS_CSS.read_text(encoding="utf-8")):
        tokens[match.group(1)] = match.group(2).lower()

    failures: list[str] = []
    print(f"[contrast] Verifying {len(CONTRAST_PAIRS)} WCAG 2.2 AA color token pairs:")
    for fg_key, bg_key, min_ratio, label in CONTRAST_PAIRS:
        if fg_key not in tokens or bg_key not in tokens:
            failures.append(f"Missing token(s) for '{label}': {fg_key}, {bg_key}")
            continue
        ratio = contrast_ratio(tokens[fg_key], tokens[bg_key])
        status = "PASS" if ratio >= min_ratio else "FAIL"
        print(
            f"  [{status}] {ratio:5.2f}:1 (min {min_ratio:.1f}:1) "
            f"{fg_key} ({tokens[fg_key]}) on {bg_key} ({tokens[bg_key]}) - {label}"
        )
        if ratio < min_ratio:
            failures.append(f"{label}: {ratio:.2f}:1 < {min_ratio:.1f}:1")

    if failures:
        print(f"[contrast] FAILED ({len(failures)} violations)")
        sys.exit(1)
    print("[contrast] PASS: All design token pairs meet WCAG 2.2 AA contrast thresholds.")


if __name__ == "__main__":
    main()
