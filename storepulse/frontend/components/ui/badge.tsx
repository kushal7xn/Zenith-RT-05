import type { HTMLAttributes } from "react";
import type { Severity } from "@/lib/types";
import { severityClass } from "@/lib/utils";

export function SeverityBadge({ severity }: { severity: Severity }) {
  return <span className={`badge ${severityClass(severity)}`}>{severity}</span>;
}

export function Badge({ className = "", ...props }: HTMLAttributes<HTMLSpanElement>) {
  return <span className={`badge ${className}`} {...props} />;
}
