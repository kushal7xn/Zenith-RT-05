import type { Severity } from "@/lib/types";

export function severityClass(severity: Severity) {
  return {
    Critical: "badge-critical",
    High: "badge-high",
    Medium: "badge-medium",
    Low: "badge-low",
  }[severity];
}

export function formatNumber(value: number) {
  return new Intl.NumberFormat("en-US").format(value);
}
