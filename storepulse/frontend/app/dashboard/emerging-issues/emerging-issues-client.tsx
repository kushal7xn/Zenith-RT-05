"use client";

import {
  day,
  Empty,
  Heading,
  Live,
  muted,
  panel,
  pct,
} from "@/components/dashboard/dashboard-data-page";
import { Evidence } from "@/components/dashboard/evidence";
import type { Breakdown, Flag } from "@/lib/api/dashboard";

export default function EmergingIssuesClient() {
  return (
    <Live<{ items: Flag[] }> path="emerging" label="Emerging flags">
      {({ items }) => (
        <>
          <Heading title={"Emerging issues · " + items.length}>
            <span className={muted}>
              Store and issue volume vs. previous week
            </span>
          </Heading>
          {!items.length ? (
            <Empty>No flags returned. Check the latest detection run.</Empty>
          ) : (
            <Live<Breakdown> path="breakdown" label="Week-over-week changes">
              {(stats) => (
                <div className="grid items-start gap-4 xl:grid-cols-2">
                  {items.map((flag) => {
                    const change = stats.changes.find(
                      (c) =>
                        c.store_id === flag.store_id &&
                        c.issue_type_id === flag.issue_type_id &&
                        c.as_of_week_start === flag.as_of_week_start,
                    );
                    const delta =
                      change?.previous != null && change.current != null
                        ? change.current - change.previous
                        : null;
                    return (
                      <article
                        key={[
                          flag.store_id,
                          flag.issue_type_id,
                          flag.as_of_week_start,
                        ].join("/")}
                        className={panel}
                      >
                        <div className="flex items-start justify-between gap-3">
                          <h3 className="font-headline text-title-lg">
                            {flag.taxonomy?.issue_type || flag.issue_type_id}
                          </h3>
                          <span className="rounded-md bg-warning/15 px-2 py-1 text-xs text-amber-800 dark:text-amber-300">
                            Flagged
                          </span>
                        </div>
                        <p className={muted}>
                          {flag.store?.store_name || flag.store_id} · Week of{" "}
                          {day(flag.as_of_week_start)}
                        </p>
                        <div className="my-4 flex flex-wrap justify-between gap-3 border-y border-light-outline py-3 dark:border-dark-outline">
                          <div>
                            <p className={muted}>Reports</p>
                            <strong>{change?.current ?? "—"}</strong>
                          </div>
                          <div>
                            <p className={muted}>Prior week</p>
                            <strong>{change?.previous ?? "—"}</strong>
                          </div>
                          <div>
                            <p className={muted}>Change</p>
                            <strong>
                              {delta == null
                                ? "Unavailable"
                                : (delta > 0 ? "+" : "") + delta}
                            </strong>
                          </div>
                          <div>
                            <p className={muted}>Confidence</p>
                            <strong>{pct(flag.confidence)}</strong>
                          </div>
                        </div>
                        <Evidence flag={flag} />
                      </article>
                    );
                  })}
                </div>
              )}
            </Live>
          )}
        </>
      )}
    </Live>
  );
}
