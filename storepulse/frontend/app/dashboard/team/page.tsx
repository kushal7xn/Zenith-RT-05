"use client";

import { useApprovalRefresh } from "@/lib/use-approval-refresh";
import { useCallback, useState } from "react";
import { Check, RefreshCw, X } from "lucide-react";
import { apiFetch } from "@/lib/api/client";

type Applicant = {
  id: string;
  email: string | null;
  full_name: string | null;
  store_id: string;
  created_at: string;
};

export default function TeamPage() {
  const [store, setStore] = useState("");
  const [items, setItems] = useState<Applicant[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async (signal: AbortSignal) => {
    await apiFetch<{ items: Applicant[]; store_id: string }>(
      "/api/v1/team/pending-staff",
      {
        method: "GET",
        signal: signal,
        cache: "no-store",
      },
    )
      .then((data) => {
        if (!signal.aborted) {
          setError("");
          setItems(data.items);
          setStore(data.store_id);
        }
      })
      .catch((e) => {
        if (!signal.aborted) setError(e.message);
      })
      .finally(() => {
        if (!signal.aborted) setLoading(false);
      });
  }, []);
  const refresh = useApprovalRefresh(saving, load);
  async function review(person: Applicant, status: "active" | "rejected") {
    setSaving(person.id);
    setError("");
    setNotice("");
    try {
      await apiFetch("/api/v1/team/" + person.id + "/review", {
        method: "PATCH",
        body: JSON.stringify({ account_status: status }),
      });
      setItems((rows) => rows.filter((row) => row.id !== person.id));
      setNotice(
        (status === "active" ? "Approved" : "Rejected") +
          " · " +
          (person.email || person.id),
      );
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Unable to save. Refresh and retry.",
      );
    } finally {
      setSaving("");
    }
  }

  return (
    <section className="mx-auto grid max-w-5xl gap-5">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-headline text-2xl">Staff access requests</h1>
          <p className="mt-2 text-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            {store && <strong>{store} · </strong>}Only pending requests for your
            store appear here. This list refreshes automatically.
          </p>
        </div>
        <button
          disabled={loading || !!saving}
          onClick={() => refresh()}
          className="inline-flex items-center gap-2 rounded-full border border-light-outline px-4 py-2 dark:border-dark-outline"
        >
          <RefreshCw size={16} />
          Refresh
        </button>
      </header>
      {notice && (
        <p role="status" className="text-light-primary dark:text-cyan">
          {notice}
        </p>
      )}
      {error && (
        <p role="alert" className="text-critical">
          {error}
        </p>
      )}
      {loading ? (
        <p role="status">Loading staff requests…</p>
      ) : !items.length && !error ? (
        <p className="rounded-xl border border-light-outline p-6 dark:border-dark-outline">
          No pending requests. Refresh when a new staff member applies.
        </p>
      ) : (
        items.map((person) => (
          <article
            key={person.id}
            className="flex flex-wrap items-center justify-between gap-5 rounded-xl border border-light-outline bg-light-surface-container p-5 dark:border-dark-outline dark:bg-dark-surface-container"
          >
            <div className="min-w-0">
              <p className="font-mono text-xs text-light-primary dark:text-cyan">
                {person.store_id} · Pending
              </p>
              <h2 className="mt-2 break-all font-headline text-lg">
                {person.email || person.id}
              </h2>
              <p className="mt-1 text-sm">
                {person.full_name && person.full_name + " · "}Requested{" "}
                {new Date(person.created_at).toLocaleDateString()}
              </p>
            </div>
            <div className="flex gap-2">
              <button
                disabled={!!saving}
                onClick={() => review(person, "active")}
                className="inline-flex items-center gap-2 rounded-full bg-light-primary px-4 py-2 text-light-on-primary disabled:opacity-50 dark:bg-dark-primary dark:text-dark-on-primary"
              >
                <Check size={16} />
                Approve
              </button>
              <button
                disabled={!!saving}
                onClick={() => review(person, "rejected")}
                className="inline-flex items-center gap-2 rounded-full border border-critical/40 px-4 py-2 text-critical disabled:opacity-50"
              >
                <X size={16} />
                Reject
              </button>
            </div>
          </article>
        ))
      )}
    </section>
  );
}
