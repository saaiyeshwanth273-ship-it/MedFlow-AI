import type { RiskLevel } from "../api/types";

const RISK_META: Record<RiskLevel, { icon: string; className: string; label: string }> = {
  CRITICAL: { icon: "▲", className: "risk-badge risk-critical", label: "Critical" },
  HIGH: { icon: "◆", className: "risk-badge risk-high", label: "High" },
  MEDIUM: { icon: "●", className: "risk-badge risk-medium", label: "Medium" },
  LOW: { icon: "✓", className: "risk-badge risk-low", label: "Low" },
  UNKNOWN: { icon: "?", className: "risk-badge risk-unknown", label: "Unknown" },
};

export function RiskBadge({ level }: { level: RiskLevel }) {
  const meta = RISK_META[level] ?? RISK_META.UNKNOWN;
  return (
    <span className={meta.className}>
      <span aria-hidden="true">{meta.icon}</span>
      <span>{meta.label}</span>
    </span>
  );
}
