import type { Flag } from "@/lib/api/dashboard";
import { accent, muted, Severity } from "./dashboard-data-page";

export function Evidence({ flag }: { flag: Flag }) {
  if (!flag.evidence_ids.length)
    return (
      <p className={muted}>
        No supporting IDs supplied. Review the flag import.
      </p>
    );
  return (
    <details className="mt-3">
      <summary className={accent + " cursor-pointer text-sm"}>
        Evidence ({flag.evidence_ids.length}) ·{" "}
        {flag.evidence_ids.slice(0, 2).join(", ")}
        {flag.evidence_ids.length > 2 ? " …" : ""}
      </summary>
      {flag.evidence_ids.map((id, index) => {
        const row = flag.evidence.find((r) => r.feedback_id === id);
        return (
          <div
            key={id + index}
            className="mt-3 border-l-2 border-electric-blue pl-3 text-sm"
          >
            <strong className="mr-3 font-mono">{id}</strong>
            {row && <Severity level={row.severity} />}
            <p className="mt-1">
              {row?.text || "No matching feedback text. Check the source ID."}
            </p>
          </div>
        );
      })}
    </details>
  );
}
