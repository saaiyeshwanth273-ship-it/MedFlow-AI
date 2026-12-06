/** Shared formatting utilities (honest Monte Carlo bounds & currency formatting). */

export function formatProbPct(prob: number | null): string {
  if (prob === null) return "Unknown";
  if (prob >= 0.995) return ">99%";
  if (prob <= 0.005) return "<1%";
  return `${(prob * 100).toFixed(1)}%`;
}

export function formatUsd(amount: number): string {
  return `$${amount.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}
