"use client";

import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  MessagesSquare,
  ShieldAlert,
} from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";

import { FeedbackImage } from "@/components/image/feedback-image";
import { VoiceText } from "@/components/voice/voice-recorder";
import { ExportSummary, TriageBadges } from "@/components/workflow/ticket-insights";
import type { Issue as Ticket } from "@/components/workflow/types";
import type {
  Breakdown,
  Issue,
  Overview,
  Week,
  RecordRow,
} from "@/lib/api/dashboard";

import {
  accent,
  Box,
  Empty,
  field,
  fmt,
  Heading,
  Live,
  muted,
  panel,
  Severity,
} from "./dashboard-data-page";

function Metrics({ data: d }: { data: Overview }) {
  const cards = [
    {
      title: "Total Feedback",
      n: d.total_feedback,
      icon: MessagesSquare,
      color: "text-light-primary dark:text-cyan",
      query: "",
    },
    {
      title: "Critical Issues",
      n: d.critical_count,
      icon: AlertTriangle,
      color: "text-critical",
      query: "?severity=critical",
    },
    {
      title: "High-Severity Issues",
      n: d.high_count,
      icon: Activity,
      color: "text-warning",
      query: "?severity=high",
    },
    {
      title: "Safety-Priority Records",
      n: d.safety_count,
      icon: ShieldAlert,
      color: "text-purple",
      query: "?safety=true",
    },
  ];
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {cards.map(({ title, n, icon: Icon, color, query }) => (
        <Link
          key={title}
          href={"/dashboard/feedback" + query}
          className={panel + " group hover:border-electric-blue"}
        >
          <div className="flex items-center justify-between">
            <Icon className={color} size={22} />
            <ArrowUpRight
              size={16}
              className="opacity-40 group-hover:opacity-100"
            />
          </div>
          <div className="mt-4 font-headline text-3xl font-bold tabular-nums">
            {fmt(n)}
          </div>
          <div className={muted}>{title}</div>
        </Link>
      ))}
    </div>
  );
}

const WeeklyChart = dynamic(() => import("./weekly-chart"), {
  ssr: false,
  loading: () => (
    <div className="h-60 animate-pulse" aria-label="Loading chart" />
  ),
});

function Trend({ weeks }: { weeks: Week[] }) {
  if (!weeks.length)
    return <Empty>No calendar weeks available. Check the week calendar.</Empty>;
  return (
    <Box
      title="Weekly feedback"
      action={
        <Link className={accent} href="/dashboard/analytics">
          {weeks.length} weeks ↗
        </Link>
      }
    >
      <WeeklyChart weeks={weeks} />
    </Box>
  );
}

function Bars({ items }: { items: [string, number][] }) {
  const max = Math.max(1, ...items.map(([, n]) => n));
  return (
    <div className="max-h-80 space-y-3 overflow-auto pr-2">
      {items.map(([name, n]) => (
        <div key={name}>
          <div className="mb-1 flex justify-between gap-2 text-sm capitalize">
            <span>{name}</span>
            <strong>{fmt(n)}</strong>
          </div>
          <div className="h-2 rounded-full bg-light-surface-container-low dark:bg-dark-surface-container-high">
            <div
              className="h-full rounded-full bg-light-primary dark:bg-cyan"
              style={{ width: (100 * n) / max + "%" }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

export function Ranking({
  issues,
  preview = false,
}: {
  issues: Issue[];
  preview?: boolean;
}) {
  if (!issues.length)
    return (
      <Empty>No classified issues. Check the classification import.</Empty>
    );
  return (
    <Box
      title={
        preview
          ? "Priority issues"
          : "Ranked by safety reports, then escalations"
      }
      action={
        preview && (
          <Link href="/dashboard/top-issues" className={accent}>
            View top 5 →
          </Link>
        )
      }
    >
      {issues.slice(0, preview ? 3 : 5).map((issue, i) => (
        <Link
          key={issue.id}
          href={
            "/dashboard/feedback?issue_type_id=" + encodeURIComponent(issue.id)
          }
          className="flex flex-wrap items-center gap-4 border-t border-light-outline py-4 hover:text-light-primary dark:border-dark-outline dark:hover:text-cyan"
        >
          <span className="font-mono text-xl text-light-primary dark:text-cyan">
            0{i + 1}
          </span>
          <div className="min-w-44 flex-1">
            <strong>{issue.name}</strong>
            <p className={muted}>
              {issue.department || "Unassigned"} · {issue.stores} stores
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span>Peak</span>
            <Severity level={issue.severity} />
            {issue.safety > 0 && (
              <span className="rounded-md bg-purple/15 px-2 py-1 text-light-tertiary dark:text-purple-200">
                {fmt(issue.safety)} safety
              </span>
            )}
            <span>{fmt(issue.escalated)} escalated</span>
          </div>
          <div className="w-20 text-right">
            <strong className="font-headline text-xl">
              {fmt(issue.count)}
            </strong>
            <p className={muted}>records</p>
          </div>
        </Link>
      ))}
    </Box>
  );
}

function Comparisons({
  data: d,
  stats: s,
}: {
  data: Overview;
  stats: Breakdown;
}) {
  const [stores, toggle] = useState(false);
  const locations: [string, number][] = stores
    ? d.stores.map((x) => [x.store_name, s.stores[x.store_id] ?? 0])
    : d.regions.map((x) => [x.region, x.feedback_count]);
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Box
        title="Feedback by location"
        action={
          <select
            aria-label="Compare locations"
            className={field}
            value={stores ? "stores" : "regions"}
            onChange={(e) => toggle(e.target.value === "stores")}
          >
            <option value="regions">Regions</option>
            <option value="stores">Stores</option>
          </select>
        }
      >
        <Bars items={locations.sort((a, b) => b[1] - a[1])} />
      </Box>
      <Box title="Severity distribution">
        <Bars items={Object.entries(s.levels).sort((a, b) => b[1] - a[1])} />
      </Box>
      <div className="lg:col-span-2">
        <Box
          title="Issue categories"
          action={<span className={muted}>{s.issues.length} categories</span>}
        >
          <Bars
            items={[...s.issues]
              .sort((a, b) => b.count - a.count)
              .map((x) => [x.name, x.count])}
          />
        </Box>
      </div>
    </div>
  );
}

export function Insights({ analytics = false }: { analytics?: boolean }) {
  return (
    <>
      <Heading title={analytics ? "Feedback analytics" : "Executive overview"}>
        {!analytics && <ExportSummary />}
        <Link className={accent} href="/dashboard/feedback">
          Explore feedback →
        </Link>
      </Heading>
      <Live<Overview> path="overview" label="Overview">
        {(data) =>
          data.total_feedback === 0 ? (
            <Empty>No classified feedback. Check the latest data import.</Empty>
          ) : (
            <>
              {!analytics && <Metrics data={data} />}
              {!analytics && (
                <Live<{ role: string }> path="profile" label="Store access">
                  {(profile) =>
                    profile.role === "manager" ? (
                      <Live<{ items: Ticket[] }>
                        path="resolutions?limit=3"
                        label="Recent store tickets"
                      >
                        {(page) => {
                          const tickets = page.items;
                          return tickets.length ? (
                            <Box
                              title="Recent store tickets"
                              action={
                                <Link
                                  className={accent}
                                  href="/dashboard/verification"
                                >
                                  Review tickets →
                                </Link>
                              }
                            >
                              {tickets.map((t) => (
                                <article
                                  key={t.id}
                                  className="grid gap-2 border-t border-light-outline py-3 dark:border-dark-outline"
                                >
                                  <p className={muted}>
                                    {t.feedback_id} · {t.store_id}
                                  </p>
                                  {t.feedback && (
                                    <>
                                      <VoiceText
                                        data={t.feedback}
                                        text={t.feedback.text}
                                      />
                                      <FeedbackImage
                                        url={t.feedback.image_url}
                                        compact
                                      />
                                    </>
                                  )}
                                  <TriageBadges data={t.feedback?.triage} />
                                  {t.staff_note && (
                                    <>
                                      <strong>Staff note</strong>
                                      <VoiceText data={t} text={t.staff_note} />
                                    </>
                                  )}
                                </article>
                              ))}
                            </Box>
                          ) : null;
                        }}
                      </Live>
                    ) : null
                  }
                </Live>
              )}
              <Live<Breakdown>
                path="breakdown"
                label="Weekly trends and categories"
              >
                {(stats) => (
                  <>
                    <Trend weeks={stats.weeks.slice(-26)} />
                    {analytics ? (
                      <Comparisons data={data} stats={stats} />
                    ) : (
                      <Ranking issues={stats.issues} preview />
                    )}
                  </>
                )}
              </Live>
              {!analytics && (
                <Box
                  title="Recent critical incidents"
                  action={
                    <Link href="/dashboard/critical-issues" className={accent}>
                      View all →
                    </Link>
                  }
                >
                  <Live<{ items: RecordRow[] }>
                    path="feedback?severity=critical&limit=3"
                    label="Incidents"
                  >
                    {(d) =>
                      d.items.length ? (
                        d.items.map((r) => (
                          <details
                            key={r.feedback_id}
                            className="border-t border-light-outline py-3 dark:border-dark-outline"
                          >
                            <summary className="cursor-pointer">
                              <strong>{r.issue_type}</strong> ·{" "}
                              {r.store?.store_name || r.store_id} ·{" "}
                              {r.department}
                            </summary>
                            <p className={muted}>{r.feedback_id}</p>
                            <VoiceText
                              data={r}
                              text={r.text ?? "Feedback unavailable"}
                            />
                            <FeedbackImage url={r.image_url} compact />
                            <TriageBadges data={r.triage} />
                          </details>
                        ))
                      ) : (
                        <p>No critical incidents found.</p>
                      )
                    }
                  </Live>
                </Box>
              )}
              <div className="flex flex-wrap justify-between gap-3">
                {!analytics && (
                  <Live<{ total: number }>
                    path="feedback?actionable=1&limit=1"
                    label="Actionable feedback"
                  >
                    {(d) => (
                      <Link
                        className={accent}
                        href="/dashboard/feedback?actionable=1"
                      >
                        {fmt(d.total)} actionable records →
                      </Link>
                    )}
                  </Live>
                )}
                <Link href="/dashboard/emerging-issues" className={accent}>
                  {data.emerging_incident_count} emerging flags →
                </Link>
                <Link href="/dashboard/reports" className={accent}>
                  Reports &amp; evidence →
                </Link>
              </div>
            </>
          )
        }
      </Live>
    </>
  );
}
