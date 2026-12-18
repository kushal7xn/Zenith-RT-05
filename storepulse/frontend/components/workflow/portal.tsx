"use client";

import { Activity, RefreshCw, LogOut } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import {
  field,
  Heading,
  muted,
  panel,
  Empty,
} from "@/components/dashboard/dashboard-data-page";
import {
  VoiceRecorder,
  VoiceText,
  type Draft,
} from "@/components/voice/voice-recorder";
import { apiFetch } from "@/lib/api/client";
import { dashboardCache } from "@/lib/api/read-cache";
import { signOut } from "@/lib/auth";
import { matches, type Portal } from "@/lib/portals";

import { FeedbackImage } from "@/components/image/feedback-image";
import { SubmitForm, Badge, Prediction, primary } from "./submit";
import { TriageBadges } from "./ticket-insights";
import { statuses, type Issue, type Status, type Account } from "./types";

type Page = { version: string; items: Issue[]; has_more: boolean };
const pageSize = 25;
function Review({
  item,
  portal,
  onChange,
}: {
  item: Issue;
  portal: Portal;
  onChange: () => void;
}) {
  const [voice, setVoice] = useState<Draft | null>(null);
  const [recording, setRecording] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const verifying =
    portal === "manager" && item.status === "pending_verification";
  const working =
    portal !== "customer" &&
    ["open", "in_progress", "reopened"].includes(item.status);
  async function update(status: Status) {
    if (busy || recording) return;
    const reviewed = voice ? voice.translated_text.trim() : note.trim();
    if (
      voice &&
      (!voice.original_transcript.trim() ||
        !reviewed ||
        reviewed.length > 2000 ||
        voice.original_transcript.length > 5000)
    ) {
      setError("Review the original and English note first.");
      return;
    }
    if (status === "pending_verification" && !reviewed) {
      setError("Describe the fix before sending it for review.");
      return;
    }
    setError("");
    setBusy(true);
    const endpoint = verifying ? "manager-verify" : "staff-update";
    try {
      await apiFetch("/api/v1/resolutions/" + item.id + "/" + endpoint, {
        method: "PATCH",
        body: JSON.stringify({
          status,
          ...(!verifying && voice ? voice : {}),
          [verifying ? "manager_note" : "staff_note"]: reviewed || null,
        }),
      });
      setNote("");
      setVoice(null);
      onChange();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not update the issue.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <article className={panel + " grid gap-3"}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Badge status={item.status} />
        <span className={muted}>
          {item.store_id} · {new Date(item.updated_at).toLocaleString()}
        </span>
      </div>
      <span className="break-all font-mono text-xs text-light-primary dark:text-cyan">
        {item.feedback_id}
      </span>
      {item.feedback ? (
        <>
          <VoiceText data={item.feedback} text={item.feedback.text} />
          <FeedbackImage url={item.feedback.image_url} />
          {portal !== "customer" && <TriageBadges data={item.feedback.triage} />}
          <Prediction data={item.feedback} />
        </>
      ) : (
        <p className={muted}>
          Original feedback unavailable. Refresh or check the record ID.
        </p>
      )}
      {item.staff_note && (
        <div className="break-words rounded-md bg-light-surface-container-low p-3 dark:bg-dark-surface-container-low">
          <strong>Staff note</strong>
          <VoiceText data={item} text={item.staff_note} />
        </div>
      )}
      {item.manager_note && (
        <p className="break-words">
          <strong>Manager note · </strong>
          {item.manager_note}
        </p>
      )}
      {(working || verifying) && (
        <fieldset disabled={busy} className="grid gap-3">
          {!verifying && (
            <VoiceRecorder
              value={voice}
              onChange={setVoice}
              onBusy={setRecording}
              maxLength={2000}
            />
          )}
          <label hidden={!!voice} className={muted}>
            {verifying
              ? "Manager note (optional)"
              : "Staff note (required to send for review)"}
            <textarea
              className={
                field +
                " mt-1 w-full text-light-on-surface dark:text-dark-on-surface"
              }
              maxLength={2000}
              rows={2}
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </label>
          <div className="flex flex-wrap gap-3">
            {verifying ? (
              <>
                <button className={primary} onClick={() => update("solved")}>
                  Verify &amp; Mark Solved
                </button>
                <button className={field} onClick={() => update("reopened")}>
                  Reopen
                </button>
              </>
            ) : (
              <>
                {item.status !== "in_progress" && (
                  <button
                    className={field}
                    disabled={recording}
                    onClick={() => update("in_progress")}
                  >
                    Start Progress
                  </button>
                )}
                <button
                  className={primary}
                  disabled={recording}
                  onClick={() => update("pending_verification")}
                >
                  Mark Resolved → Send to Manager
                </button>
              </>
            )}
          </div>
        </fieldset>
      )}
      {error && (
        <p role="alert" className="text-critical">
          {error}
        </p>
      )}
    </article>
  );
}

function Queue({
  portal,
  filter,
  offset,
  refresh,
  move,
}: {
  portal: Portal;
  filter: string;
  offset: number;
  refresh: number;
  move: (offset: number) => void;
}) {
  const [page, setPage] = useState<Page>();
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [revision, refreshNow] = useState(0);
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const fresh = () => ({
      method: "GET",
      cache: "no-store" as const,
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(25000)]),
    });
    async function load() {
      if (!active || document.hidden) return;
      try {
        const query = new URLSearchParams({
          limit: String(pageSize),
          offset: String(offset),
        });
        if (filter) query.set("status", filter);
        const data = await apiFetch<Page>(
          "/api/v1/resolutions?" + query,
          fresh(),
        );
        if (!active) return;
        setPage(data);
        setError("");
        // Server wakes this request on commit, or after 12 s for out-of-process changes.
        try {
          await apiFetch(
            "/api/v1/resolutions/changes?after=" + data.version,
            fresh(),
          );
        } catch {
          if (active) timer = setTimeout(load, 4000);
          return;
        }
        if (active) timer = setTimeout(load, 0);
      } catch (e) {
        if (active)
          setError(
            e instanceof Error ? e.message : "Could not load the queue.",
          );
      }
    }
    const refetch = () => refreshNow((n) => n + 1);
    void load();
    document.addEventListener("visibilitychange", refetch);
    return () => {
      active = false;
      controller.abort();
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", refetch);
    };
  }, [filter, offset, revision, refresh]);
  return (
    <>
      {message && (
        <p role="status" className={muted}>
          {message}
        </p>
      )}
      {error ? (
        <div role="alert" className={panel}>
          {error}{" "}
          <button className={field} onClick={() => refreshNow((n) => n + 1)}>
            Retry
          </button>
        </div>
      ) : !page ? (
        <p role="status">Loading issues…</p>
      ) : !page.items.length ? (
        <Empty>
          No issues in this view. Select another status or submit feedback.
        </Empty>
      ) : (
        page.items.map((item) => (
          <Review
            key={item.id + item.updated_at}
            item={item}
            portal={portal}
            onChange={() => {
              setMessage("Saved · " + item.feedback_id);
              refreshNow((n) => n + 1);
            }}
          />
        ))
      )}
      <div className="flex flex-wrap justify-between gap-3">
        <button
          className={field + " flex items-center gap-2"}
          onClick={() => refreshNow((n) => n + 1)}
        >
          <RefreshCw size={14} />
          Refresh
        </button>
        <div className="flex gap-2">
          <button
            className={field + " disabled:opacity-40"}
            disabled={!offset}
            onClick={() => move(offset - pageSize)}
          >
            Previous
          </button>
          <button
            className={field + " disabled:opacity-40"}
            disabled={!page?.has_more}
            onClick={() => move(offset + pageSize)}
          >
            Next
          </button>
        </div>
      </div>
    </>
  );
}

function Workspace({
  portal,
  account,
  initialSubmit,
}: {
  portal: Portal;
  account: Account;
  initialSubmit: boolean;
}) {
  const [filter, setFilter] = useState(
    portal === "manager" ? "pending_verification" : "",
  );
  const [submit, setSubmit] = useState(initialSubmit);
  const [offset, move] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const title =
    portal === "customer"
      ? "Customer feedback"
      : portal === "staff"
        ? "Store issues"
        : "Verification queue";
  return (
    <div className="grid min-w-0 gap-5">
      <Heading title={title}>
        <span className={muted}>
          {account.full_name} ·{" "}
          {account.store_id ||
            (portal === "manager" ? "All stores" : "Customer")}
        </span>
      </Heading>
      {portal !== "customer" && (
        <div className="flex flex-wrap gap-3">
          <button
            className={submit ? field : primary}
            aria-pressed={!submit}
            onClick={() => setSubmit(false)}
          >
            Issue queue
          </button>
          <button
            className={submit ? primary : field}
            aria-pressed={submit}
            onClick={() => setSubmit(true)}
          >
            Submit feedback
          </button>
        </div>
      )}
      {(portal === "customer" || submit) && (
        <SubmitForm
          account={account}
          onSaved={() => {
            move(0);
            setFilter("");
            setRefresh((n) => n + 1);
          }}
        />
      )}
      {!submit && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-headline text-title-lg">
              {portal === "customer"
                ? "My requests"
                : "Problems and resolutions"}
            </h2>
            <select
              className={field}
              aria-label="Filter by status"
              value={filter}
              onChange={(e) => {
                setFilter(e.target.value);
                move(0);
              }}
            >
              <option value="">All statuses</option>
              {Object.entries(statuses).map(([k, v]) => (
                <option value={k} key={k}>
                  {v}
                </option>
              ))}
            </select>
          </div>
          <Queue
            key={filter + ":" + offset}
            portal={portal}
            filter={filter}
            offset={offset}
            move={move}
            refresh={refresh}
          />
        </>
      )}
    </div>
  );
}

function Manager({ account }: { account: Account }) {
  const params = useSearchParams();
  return (
    <Workspace
      portal="manager"
      account={account}
      initialSubmit={params.get("submit") === "1"}
    />
  );
}

export function PortalPage({ portal }: { portal: Portal }) {
  const [account, setAccount] = useState<Account>();
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    try {
      const data = await apiFetch<Account>("/api/v1/profile", {
        method: "GET",
        cache: "no-store",
      });
      if (!matches(portal, data.role)) {
        window.location.replace("/login");
        return;
      }
      setAccount(data);
      setError("");
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Unable to check your account.",
      );
    }
  }, [portal]);
  useEffect(() => {
    void load();
  }, [load]);
  const content = error ? (
    <div className={panel} role="alert">
      {error}{" "}
      <button className={field} onClick={load}>
        Retry
      </button>
    </div>
  ) : !account ? (
    <p>Checking workspace…</p>
  ) : portal === "manager" ? (
    <Manager account={account} />
  ) : (
    <Workspace portal={portal} account={account} initialSubmit={false} />
  );
  if (portal === "manager") return content;
  return (
    <main className="min-h-screen bg-light-surface font-body text-light-on-surface dark:bg-dark-surface dark:text-dark-on-surface">
      <header className="border-b border-light-outline bg-light-surface-container dark:border-dark-outline dark:bg-dark-surface-container-low">
        <div className="mx-auto flex max-w-4xl items-center justify-between gap-3 p-5">
          <span className="flex items-center gap-2 font-headline text-title-lg">
            <Activity className="text-light-primary dark:text-cyan" />
            StorePulse
          </span>
          <button
            className={field + " flex items-center gap-2"}
            onClick={async () => {
              dashboardCache.reset();
              await signOut();
              window.location.replace("/login");
            }}
          >
            <LogOut size={15} />
            Sign out
          </button>
        </div>
      </header>
      <div className="mx-auto max-w-4xl p-5 md:py-10">{content}</div>
    </main>
  );
}
