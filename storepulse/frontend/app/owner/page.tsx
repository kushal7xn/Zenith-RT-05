"use client";

import { Check, RefreshCw, X } from "lucide-react";
import { useCallback, useState } from "react";

import { ExportSummary } from "@/components/workflow/ticket-insights";
import { apiFetch } from "@/lib/api/client";
import { useApprovalRefresh } from "@/lib/use-approval-refresh";

type Manager = {
  id: string;
  email: string | null;
  full_name: string | null;
  store_id: string;
  created_at: string;
};
type Store = {
  store_id: string;
  store_name: string;
  manager: Manager | null;
  pending_count: number;
};
const panel =
  "rounded-xl border border-light-outline bg-light-surface-container p-5 dark:border-dark-outline dark:bg-dark-surface-container";
const button =
  "inline-flex items-center justify-center gap-2 rounded-full border border-light-outline px-4 py-2 text-sm disabled:opacity-50 dark:border-dark-outline";
const identity = (m: Manager) => m.email || m.full_name || m.id;

export default function Owner() {
  const [stores, setStores] = useState<Store[]>([]);
  const [queue, setQueue] = useState<Manager[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [search, setSearch] = useState("");
  const load = useCallback(async (signal: AbortSignal) => {
    const options = {
      method: "GET",
      cache: "no-store",
      signal: signal,
    } as const;
    await Promise.all([
      apiFetch<{ items: Store[] }>("/api/v1/owner/stores-overview", options),
      apiFetch<{ items: Manager[] }>("/api/v1/owner/pending-managers", options),
    ])
      .then(([roster, requests]) => {
        if (!signal.aborted) {
          if (!Array.isArray(roster.items) || !Array.isArray(requests.items)) {
            throw new Error("Invalid manager request response.");
          }
          setError("");
          setStores(roster.items);
          setQueue(requests.items);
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
  async function review(
    person: Manager,
    account_status: "active" | "rejected",
  ) {
    setSaving(person.id);
    setMessage("");
    try {
      await apiFetch("/api/v1/owner/managers/" + person.id + "/review", {
        method: "PATCH",
        body: JSON.stringify({ account_status }),
      });
      setQueue((rows) => rows.filter((row) => row.id !== person.id));
      setMessage(
        (account_status === "active" ? "Approved" : "Rejected") +
          " · " +
          identity(person),
      );
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Review failed. Try again.");
    } finally {
      setSaving("");
      refresh();
    }
  }
  const filled = stores.filter((s) => s.manager).length;
  const filtered = stores.filter((s) =>
    [s.store_name, s.store_id, s.manager ? identity(s.manager) : "Vacant"]
      .join(" ")
      .toLowerCase()
      .includes(search.trim().toLowerCase()),
  );
  return (
    <div className="grid gap-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <span className="font-mono text-mono-sm uppercase tracking-wider text-light-primary dark:text-cyan">
            Company Owner
          </span>
          <h2 className="mt-1 font-headline text-headline-lg-mobile md:text-headline-lg">
            Store management
          </h2>
          <p className="mt-1 font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Approve store manager requests and review assignment coverage across
            all stores.
          </p>
        </div>
        <ExportSummary allStores />
        <button
          className={button}
          disabled={loading || !!saving}
          onClick={() => refresh()}
        >
          <RefreshCw size={16} />
          Refresh
        </button>
      </header>
      {message && <p role="status">{message}</p>}
      {loading ? (
        <p role="status">Loading manager assignments…</p>
      ) : error ? (
        <p role="alert" className="text-critical">
          {error} Use Refresh to retry.
        </p>
      ) : (
        <>
          <div className="grid grid-cols-3 gap-3">
            {[
              ["Assigned", filled],
              ["Vacant", stores.length - filled],
              ["Pending", queue.length],
            ].map(([label, count]) => (
              <div key={label} className={panel}>
                <span className="text-sm">{label}</span>
                <div className="mt-2 font-headline text-3xl text-light-primary dark:text-cyan">
                  {count}
                </div>
              </div>
            ))}
          </div>
          <section className={panel}>
            <h2 className="font-headline text-xl">Manager requests</h2>
            {!queue.length && (
              <p className="mt-3 text-sm">
                No pending requests. New requests appear automatically.
              </p>
            )}
            {queue.map((m) => {
              const store = stores.find((s) => s.store_id === m.store_id);
              return (
                <article
                  key={m.id}
                  className="mt-4 flex flex-wrap items-center justify-between gap-4 border-t border-light-outline pt-4 dark:border-dark-outline"
                >
                  <div>
                    <p className="break-all font-medium">{identity(m)}</p>
                    <p className="mt-1 text-sm">
                      {store?.store_name} · {m.store_id} ·{" "}
                      {new Date(m.created_at).toLocaleDateString()}
                    </p>
                    {!store && (
                      <p role="alert" className="text-sm text-critical">
                        Unknown store. Check the assignment before approving.
                      </p>
                    )}
                    {store?.manager && (
                      <p className="text-sm text-critical">
                        Manager already assigned
                      </p>
                    )}
                  </div>
                  <div className="flex gap-2">
                    <button
                      className={
                        button +
                        " bg-light-primary text-light-on-primary dark:bg-dark-primary dark:text-dark-on-primary"
                      }
                      disabled={!store || !!store.manager || !!saving}
                      onClick={() => review(m, "active")}
                    >
                      <Check size={16} />
                      Approve
                    </button>
                    <button
                      className={button + " text-critical"}
                      disabled={!!saving}
                      onClick={() => review(m, "rejected")}
                    >
                      <X size={16} />
                      Reject
                    </button>
                  </div>
                </article>
              );
            })}
          </section>
          <section className={panel}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="font-headline text-xl">Store roster</h2>
              <input
                type="search"
                aria-label="Search stores and managers"
                placeholder="Search stores or managers"
                className="rounded-md border border-light-outline bg-transparent px-3 py-2 text-sm dark:border-dark-outline"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            {!filtered.length ? (
              <p className="mt-4">
                {stores.length
                  ? "No matching stores. Clear the search."
                  : "No stores returned. Refresh to retry."}
              </p>
            ) : (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr>
                      <th className="py-3">Store</th>
                      <th>Active manager</th>
                      <th className="text-right">Pending</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.map((s) => (
                      <tr
                        key={s.store_id}
                        className="border-t border-light-outline dark:border-dark-outline"
                      >
                        <td className="py-3 pr-4">
                          {s.store_name}
                          <div className="font-mono text-xs opacity-70">
                            {s.store_id}
                          </div>
                        </td>
                        <td>
                          {s.manager ? (
                            identity(s.manager)
                          ) : (
                            <span className="text-light-primary dark:text-cyan">
                              Vacant
                            </span>
                          )}
                        </td>
                        <td className="text-right">{s.pending_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
