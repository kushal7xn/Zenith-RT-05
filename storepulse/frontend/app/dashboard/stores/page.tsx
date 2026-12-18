"use client";
import { useState } from "react";
import Link from "next/link";
import { Store as StoreIcon } from "lucide-react";
import {
  Heading,
  Live,
  accent,
  Empty,
  field,
  fmt,
  muted,
  panel,
} from "@/components/dashboard/dashboard-data-page";
import type { Store, Breakdown, Flag } from "@/lib/api/dashboard";

function Directory({ stores }: { stores: Store[] }) {
  const [region, setRegion] = useState("");
  const [search, setSearch] = useState("");
  const [selected, select] = useState("");
  const visible = stores.filter(
    (s) =>
      (!region || region === s.region) &&
      [s.store_name, s.store_id, s.city, s.format]
        .join(" ")
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
  );
  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <input
          className={field + " flex-1"}
          type="search"
          aria-label="Search stores"
          placeholder="Name, city, format or store ID"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          aria-label="Region"
          className={field}
          value={region}
          onChange={(e) => setRegion(e.target.value)}
        >
          <option value="">All regions</option>
          {Array.from(new Set(stores.map((s) => s.region)))
            .sort()
            .map((r) => (
              <option key={r}>{r}</option>
            ))}
        </select>
        <span className={muted}>
          {visible.length} of {stores.length} stores
        </span>
      </div>
      {!visible.length && (
        <Empty>No matching stores. Clear the search or region filter.</Empty>
      )}
      <Live<Breakdown> path="breakdown" label="Store counts">
        {(stats) => (
          <Live<{ items: Flag[] }> path="emerging" label="Emerging flags">
            {(flags) => (
              <div className="grid items-start gap-4 md:grid-cols-2 2xl:grid-cols-3">
                {visible.map((s) => {
                  const id = encodeURIComponent(s.store_id);
                  const url = "/dashboard/feedback?store_id=" + id;
                  return (
                    <article key={id} className={panel}>
                      <div className="flex items-center gap-2 text-light-primary dark:text-cyan">
                        <StoreIcon size={17} />
                        <span className="font-mono text-xs">
                          {s.store_id} · {s.region}
                        </span>
                      </div>
                      <h3 className="mt-2 font-headline text-title-lg">
                        {s.store_name}
                      </h3>
                      <p className={muted}>
                        {s.format} · {s.city}
                      </p>
                      <div className="my-4 flex flex-wrap gap-4 text-sm">
                        <strong>
                          {fmt(stats.stores[s.store_id] ?? 0)} records
                        </strong>
                        <span>
                          {
                            flags.items.filter((f) => f.store_id === s.store_id)
                              .length
                          }{" "}
                          emerging flags
                        </span>
                      </div>
                      <div className="flex justify-between gap-2 text-sm">
                        <button
                          className={accent}
                          aria-expanded={selected === id}
                          onClick={() => select(selected === id ? "" : id)}
                        >
                          {selected === id ? "Hide counts" : "Inspect issues"}
                        </button>
                        <Link prefetch={false} href={url} className={accent}>
                          Full history →
                        </Link>
                      </div>
                      {selected === id && (
                        <div className="mt-4 grid gap-2 border-t border-dark-outline pt-3">
                          {["actionable=1", "severity=critical"].map(
                            (filter) => (
                              <Live<{ total: number }>
                                key={filter}
                                path={
                                  "feedback?store_id=" +
                                  id +
                                  "&" +
                                  filter +
                                  "&limit=1"
                                }
                                label="Issue count"
                              >
                                {(d) => (
                                  <Link
                                    className={accent}
                                    href={url + "&" + filter}
                                  >
                                    {filter === "actionable=1"
                                      ? "Actionable"
                                      : "Critical"}{" "}
                                    · {fmt(d.total)} →
                                  </Link>
                                )}
                              </Live>
                            ),
                          )}
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
            )}
          </Live>
        )}
      </Live>
    </>
  );
}

export default function Stores() {
  return (
    <>
      <Heading title="Store Intelligence" />
      <Live<{ items: Store[] }> path="stores" label="Store directory">
        {(d) => <Directory stores={d.items} />}
      </Live>
    </>
  );
}
