"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { Search } from "lucide-react";
import {
  accent,
  day,
  field,
  fmt,
  Heading,
  Live,
  muted,
  panel,
  pct,
  Severity,
} from "@/components/dashboard/dashboard-data-page";
import { FeedbackImage } from "@/components/image/feedback-image";
import type { RecordRow, Store } from "@/lib/api/dashboard";

type Feed = {
  items: RecordRow[];
  total: number;
  offset: number;
  limit: number;
};

export default function FeedbackScreen() {
  const params = useSearchParams();
  const router = useRouter();
  const route = usePathname();
  const critical = route === "/dashboard/critical-issues";
  const query = new URLSearchParams();
  for (const name of [
    "search",
    "severity",
    "safety",
    "store_id",
    "issue_type_id",
    "region",
    "sort",
    "actionable",
    "start_date",
    "end_date",
    "offset",
  ]) {
    const value = params.get(name);
    if (value) query.set(name, value);
  }
  if (critical) query.set("severity", "critical");
  query.set("limit", "20");
  function move(offset: number) {
    const next = new URLSearchParams(query);
    next.set("offset", String(offset));
    router.push(route + "?" + next);
  }
  return (
    <>
      <Heading title={critical ? "Critical incidents" : "Feedback explorer"}>
        <Link href={route} className={accent}>
          Clear filters
        </Link>
      </Heading>
      <form
        key={[
          "search",
          "severity",
          "safety",
          "store_id",
          "issue_type_id",
          "sort",
          "region",
          "actionable",
          "start_date",
        ]
          .map((name) => query.get(name))
          .join("|")}
        className={panel + " flex flex-wrap gap-3"}
        onSubmit={(event) => {
          event.preventDefault();
          const next = new URLSearchParams();
          new FormData(event.currentTarget).forEach((value, key) => {
            if (key === "week" && value) {
              const [start, end] = String(value).split("|");
              next.set("start_date", start);
              next.set("end_date", end + "T23:59:59.999999Z");
            } else if (String(value).trim())
              next.set(key, String(value).trim());
          });
          // The API gives region precedence. A specific store must win instead.
          if (next.has("store_id")) next.delete("region");
          router.push(route + "?" + next);
        }}
      >
        <input
          name="search"
          type="search"
          aria-label="Search feedback text"
          placeholder="Search feedback text"
          maxLength={200}
          defaultValue={query.get("search") ?? ""}
          className={field + " min-w-0 flex-1"}
        />
        <select
          disabled={critical}
          aria-label="Severity"
          name="severity"
          defaultValue={query.get("severity") ?? ""}
          className={field}
        >
          <option value="">All severities</option>
          {["critical", "high", "medium", "low"].map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        <select
          aria-label="Safety"
          name="safety"
          defaultValue={query.get("safety") ?? ""}
          className={field}
        >
          <option value="">All safety flags</option>
          <option value="true">Safety priority</option>
          <option value="false">Unflagged</option>
        </select>
        <Live<{ items: Store[] }> path="stores" label="Stores">
          {(data) => (
            <>
              <select
                aria-label="Region"
                name="region"
                className={field}
                defaultValue={query.get("region") ?? ""}
              >
                <option value="">All regions</option>
                {Array.from(new Set(data.items.map((s) => s.region)))
                  .sort()
                  .map((r) => (
                    <option key={r}>{r}</option>
                  ))}
              </select>
              <select
                name="store_id"
                aria-label="Store"
                className={field + " max-w-48"}
                defaultValue={query.get("store_id") ?? ""}
              >
                <option value="">All stores</option>
                {data.items
                  .filter(
                    (s) =>
                      !query.has("region") || s.region === query.get("region"),
                  )
                  .map((s) => (
                    <option value={s.store_id} key={s.store_id}>
                      {s.store_name}
                    </option>
                  ))}
              </select>
            </>
          )}
        </Live>
        <Live<{ items: { issue_type_id: string; issue_type: string }[] }>
          path="taxonomy"
          label="Issues"
        >
          {(data) => (
            <select
              name="issue_type_id"
              aria-label="Issue category"
              className={field + " max-w-48"}
              defaultValue={query.get("issue_type_id") ?? ""}
            >
              <option value="">All issues</option>
              {data.items.map((s) => (
                <option value={s.issue_type_id} key={s.issue_type_id}>
                  {s.issue_type}
                </option>
              ))}
            </select>
          )}
        </Live>
        <Live<{
          items: { week_start: string; week_end: string; week_index: number }[];
        }>
          path="weeks"
          label="Weeks"
        >
          {({ items }) => (
            <select
              name="week"
              aria-label="Week"
              className={field}
              defaultValue={
                query.has("start_date")
                  ? query.get("start_date") +
                    "|" +
                    query.get("end_date")?.slice(0, 10)
                  : ""
              }
            >
              <option value="">All weeks</option>
              {items.map((w) => (
                <option
                  key={w.week_index}
                  value={w.week_start + "|" + w.week_end}
                >
                  Week {w.week_index} · {day(w.week_start)}
                </option>
              ))}
            </select>
          )}
        </Live>
        <select
          aria-label="Actionable"
          name="actionable"
          className={field}
          defaultValue={query.get("actionable") ?? ""}
        >
          <option value="">All records</option>
          <option value="1">Actionable</option>
          <option value="0">Non-actionable</option>
        </select>
        <select
          aria-label="Sort"
          name="sort"
          className={field}
          defaultValue={query.get("sort") ?? ""}
        >
          <option value="">Newest first</option>
          <option value="created_at.asc">Oldest first</option>
          <option value="confidence.desc">Highest confidence</option>
          <option value="confidence.asc">Lowest confidence</option>
          <option value="escalate.desc,confidence.desc">
            Escalations first
          </option>
        </select>
        <button className="flex items-center gap-2 rounded-md bg-light-primary px-4 py-2 text-sm text-white dark:bg-cyan dark:text-primary-navy">
          <Search size={16} />
          Apply
        </button>
      </form>
      <Live<Feed> path={"feedback?" + query} label="Feedback">
        {({ items, total, limit, offset }) => (
          <section className={panel}>
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <strong>
                {items.length
                  ? fmt(offset + 1) +
                    "–" +
                    fmt(offset + items.length) +
                    " of " +
                    fmt(total)
                  : "No matches. Clear filters or try a different search."}
              </strong>
              <div className="flex gap-2">
                <button
                  className={field + " disabled:opacity-40"}
                  disabled={!offset}
                  onClick={() => move(Math.max(0, offset - limit))}
                >
                  Previous
                </button>
                <button
                  className={field + " disabled:opacity-40"}
                  disabled={offset + limit >= total}
                  onClick={() => move(offset + limit)}
                >
                  Next
                </button>
              </div>
            </div>
            {!!items.length && (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[800px] text-left text-sm">
                  <thead className={muted}>
                    <tr>
                      {[
                        "Store / ID",
                        "Feedback",
                        "Issue",
                        "Severity",
                        "Safety",
                        "Confidence",
                      ].map((h) => (
                        <th className="py-3 pr-3" key={h}>
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((r) => (
                      <tr
                        key={r.feedback_id}
                        className="border-t border-light-outline align-top dark:border-dark-outline"
                      >
                        <td className="py-4 pr-4">
                          {r.store?.store_name || r.store_id}
                          <p className={muted}>{r.store_id}</p>
                          <div className="mt-1 font-mono text-xs opacity-65">
                            {r.feedback_id}
                          </div>
                        </td>
                        <td className="w-2/5 py-4 pr-4 break-words">
                          {r.text || "No text supplied"}
                          <FeedbackImage url={r.image_url} compact />
                          <p className={muted + " mt-1"}>
                            {r.channel} · {r.created_at && day(r.created_at)}
                          </p>
                        </td>
                        <td className="py-4 pr-4">
                          {r.issue_type || r.issue_type_id}
                          <p className={muted}>{r.department}</p>
                          <p className="mt-1 text-xs">
                            {r.escalate
                              ? "Escalation flagged"
                              : r.actionable
                                ? "Actionable"
                                : "Non-actionable"}
                          </p>
                        </td>
                        <td className="py-4 pr-4">
                          <Severity level={r.severity} />
                        </td>
                        <td className="py-4 pr-4">
                          {r.safety_flag == null
                            ? "—"
                            : r.safety_flag
                              ? "Flagged"
                              : "No"}
                        </td>
                        <td className="py-4 font-mono">{pct(r.confidence)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}
      </Live>
    </>
  );
}
