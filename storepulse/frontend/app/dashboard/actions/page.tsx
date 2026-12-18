"use client";
import { useState } from "react";
import Link from "next/link";
import {
  Heading,
  Live,
  Severity,
  Empty,
  accent,
  muted,
  field,
  panel,
  pct,
} from "@/components/dashboard/dashboard-data-page";
import { FeedbackImage } from "@/components/image/feedback-image";
import type { RecordRow } from "@/lib/api/dashboard";

export default function Actions() {
  const [department, setDepartment] = useState("");
  return (
    <>
      <Heading title="Action Center">
        <Link className={accent} href="/dashboard/feedback?actionable=1">
          All actionable feedback →
        </Link>
      </Heading>
      <Live<{ items: RecordRow[] }> path="actions" label="Priority queue">
        {({ items }) => {
          const visible = items.filter(
            (i) => !department || i.department === department,
          );
          return (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className={muted}>
                  Read-only · {items.length} highest-priority actionable
                  records, safety first
                </p>
                <select
                  className={field}
                  aria-label="Responsible function"
                  value={department}
                  onChange={(e) => setDepartment(e.target.value)}
                >
                  <option value="">All departments</option>
                  {Array.from(new Set(items.map((i) => i.department))).map(
                    (d) => d && <option key={d}>{d}</option>,
                  )}
                </select>
              </div>
              {!visible.length && (
                <Empty>
                  No actionable records. Check the selected department or
                  classification import.
                </Empty>
              )}
              <section className={panel}>
                {visible.map((r) => (
                  <details
                    key={r.feedback_id}
                    className="border-b border-light-outline py-4 last:border-none dark:border-dark-outline"
                  >
                    <summary className="cursor-pointer">
                      <Severity level={r.severity} />{" "}
                      <strong className="mx-2">{r.issue_type}</strong>
                      <span className={muted}>
                        {r.store?.store_name || r.store_id} · {r.department}{" "}
                        {r.safety_flag ? "· Safety" : ""}{" "}
                        {r.escalate ? "· Escalation flagged" : ""}
                      </span>
                    </summary>
                    <p className="my-3">{r.text || "No text supplied"}</p>
                    <FeedbackImage url={r.image_url} />
                    <p className={muted}>
                      {r.feedback_id} · {r.channel} · {pct(r.confidence)}{" "}
                      confidence
                    </p>
                  </details>
                ))}
              </section>
            </>
          );
        }}
      </Live>
    </>
  );
}
