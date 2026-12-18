"use client";

import { Download } from "lucide-react";
import { useState } from "react";
import { apiFetch } from "@/lib/api/client";
import type { Triage } from "./types";

export function TriageBadges({ data }: { data?: Triage }) {
  if (!data) return null;
  const badge = "rounded-full border border-light-outline px-2 py-0.5 dark:border-dark-outline";
  return (
    <div className="my-2 grid gap-2 text-sm">
      <div className="flex flex-wrap gap-2 text-xs">
        <span className={badge + (data.urgency === "High" ? " bg-rose-500/15 text-rose-800 dark:text-rose-300" : " bg-cyan/10")}>
          {data.urgency} urgency
        </span>
        <span className={badge}>{data.category}</span>
        <span className={badge}>{data.sentiment}</span>
      </div>
      <p><strong className="text-light-primary dark:text-cyan">{data.provider === "groq" ? "AI suggestion" : "Suggested action"}</strong> · {data.recommended_action}</p>
    </div>
  );
}

export function ExportSummary({ allStores = false }: { allStores?: boolean }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function download() {
    setBusy(true);
    setError("");
    try {
      const data = await apiFetch<{ store_id: string }>("/api/v1/executive-summary", {
        method: "GET",
        cache: "no-store",
      });
      const link = document.createElement("a");
      const file = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      link.href = URL.createObjectURL(file);
      link.download = "storepulse-" + data.store_id + "-" + new Date().toISOString().slice(0, 10) + ".json";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Export failed. Please retry.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="grid gap-1">
      <button type="button" onClick={download} disabled={busy}
        className="inline-flex items-center gap-2 rounded-lg border border-light-outline px-3 py-2 text-sm text-light-primary hover:bg-cyan/10 disabled:opacity-60 dark:border-dark-outline dark:text-cyan">
        <Download size={16} />{busy ? "Preparing…" : allStores ? "Export all stores · JSON" : "Export store summary · JSON"}
      </button>
      {error && <p role="alert" className="text-sm text-rose-700 dark:text-rose-300">{error}</p>}
    </div>
  );
}
