"use client";

import { useState } from "react";
import { Download } from "lucide-react";
import {
  Box,
  day,
  Empty,
  field,
  fmt,
  Heading,
  Live,
  muted,
} from "@/components/dashboard/dashboard-data-page";
import { Evidence } from "@/components/dashboard/evidence";
import type { Breakdown, Flag } from "@/lib/api/dashboard";

function Summary({ stats, flags }: { stats: Breakdown; flags: Flag[] }) {
  const [index, setIndex] = useState(stats.weeks.length - 1);
  const week = stats.weeks[index];
  if (!week)
    return <Empty>No reporting periods found. Check the week calendar.</Empty>;
  const previous = stats.weeks[index - 1];
  const selected = flags.filter((f) => f.as_of_week_start === week.week_start);
  const delta = previous ? week.volume - previous.volume : null;
  function download() {
    const report = {
      week,
      previous_volume: previous?.volume ?? null,
      change: delta,
      flags: selected.map(
        ({ store_id, issue_type_id, confidence, evidence_ids }) => ({
          store_id,
          issue_type_id,
          confidence,
          evidence_ids,
        }),
      ),
    };
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "storepulse-" + week.week_start + ".json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return (
    <>
      <Heading title="Weekly report">
        <div className="flex flex-wrap gap-3">
          <select
            aria-label="Report week"
            className={field}
            value={index}
            onChange={(e) => setIndex(Number(e.target.value))}
          >
            {stats.weeks
              .map((w, i) => (
                <option key={w.week_index} value={i}>
                  Week {w.week_index} · {day(w.week_start)} – {day(w.week_end)}{" "}
                  {w.week_start.slice(0, 4)} (
                  {
                    flags.filter((f) => f.as_of_week_start === w.week_start)
                      .length
                  }{" "}
                  flags)
                </option>
              ))
              .reverse()}
          </select>
          <button
            className={field + " flex items-center gap-2"}
            onClick={download}
          >
            <Download size={16} />
            Download JSON
          </button>
        </div>
      </Heading>
      <Box title={"Week " + week.week_index + " summary"}>
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
          {Object.entries({
            "Total feedback": fmt(week.volume),
            "Previous week": previous ? fmt(previous.volume) : "—",
            "Weekly change":
              delta == null ? "—" : (delta > 0 ? "+" : "") + fmt(delta),
            Critical: fmt(week.critical),
            High: fmt(week.high),
          }).map(([label, value]) => (
            <div key={label}>
              <p className={muted}>{label}</p>
              <strong className="font-headline text-2xl">{value}</strong>
            </div>
          ))}
        </div>
      </Box>
      <Box title={"Flag evidence · " + selected.length}>
        {!selected.length && (
          <p className={muted}>
            No emerging flags for this week. Select a week with flags to inspect
            evidence.
          </p>
        )}
        {selected.map((f) => (
          <article
            className="border-t border-light-outline py-4 dark:border-dark-outline"
            key={f.store_id + f.issue_type_id}
          >
            <strong>
              {f.taxonomy?.issue_type || f.issue_type_id} ·{" "}
              {f.store?.store_name || f.store_id}
            </strong>
            <Evidence flag={f} />
          </article>
        ))}
      </Box>
      <Box title="Evidence register · all weeks">
        {!flags.length && (
          <p className={muted}>
            No evidence returned. Check the latest detection run.
          </p>
        )}
        {flags.map((f) => (
          <div
            key={[f.store_id, f.issue_type_id, f.as_of_week_start].join("/")}
            className="grid gap-2 border-t border-light-outline py-3 text-sm dark:border-dark-outline md:grid-cols-[5rem_1fr_2fr]"
          >
            <span>{day(f.as_of_week_start)}</span>
            <strong>
              {f.taxonomy?.issue_type || f.issue_type_id} ·{" "}
              {f.store?.store_name || f.store_id}
            </strong>
            <span className="font-mono text-xs break-words">
              {f.evidence_ids.join(", ") || "No IDs supplied"}
            </span>
          </div>
        ))}
      </Box>
    </>
  );
}

export default function ReportsClient() {
  return (
    <Live<Breakdown> path="breakdown" label="Weekly summary">
      {(stats) => (
        <Live<{ items: Flag[] }> path="emerging" label="Source records">
          {(data) => <Summary stats={stats} flags={data.items} />}
        </Live>
      )}
    </Live>
  );
}
