"use client";

import { useEffect, useState, type ReactNode } from "react";
import { RefreshCw } from "lucide-react";
import { apiFetch } from "@/lib/api/client";

export const panel =
  "min-w-0 rounded-lg border border-light-outline bg-light-surface-container p-5 dark:border-dark-outline dark:bg-dark-surface-container";
export const muted =
  "text-sm text-light-on-surface-variant dark:text-dark-on-surface-variant";
export const accent =
  "font-medium text-light-primary dark:text-cyan hover:underline";
export const field =
  "rounded-md border border-light-outline bg-light-surface-container-low px-3 py-2 text-sm dark:border-dark-outline dark:bg-dark-surface-container-low";
export const fmt = (n: number) => n.toLocaleString("en-US");
export const pct = (n: number | null) =>
  n == null ? "—" : Math.round(n * 100) + "%";
export const day = (s: string) =>
  new Date(s).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });

export function Heading({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-3">
      <h2 className="font-headline text-headline-lg-mobile md:text-headline-lg">
        {title}
      </h2>
      {children}
    </header>
  );
}

export function Box({
  title,
  action,
  children,
}: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className={panel}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-headline text-title-lg">{title}</h3>
        {action}
      </div>
      {children}
    </section>
  );
}

export function Severity({ level }: { level: string }) {
  const color =
    level === "critical"
      ? "bg-critical/15 text-red-700 dark:text-red-300"
      : level === "high"
        ? "bg-warning/15 text-amber-800 dark:text-amber-300"
        : level === "medium"
          ? "bg-electric-blue/15 text-blue-700 dark:text-blue-300"
          : "bg-success/15 text-green-700 dark:text-green-300";
  return (
    <span
      className={
        "inline-block rounded-md px-2 py-1 text-xs font-semibold capitalize " +
        color
      }
    >
      {level}
    </span>
  );
}

type Props<T> = {
  path: string;
  label: string;
  children: (data: T) => ReactNode;
};

export function Live<T>(props: Props<T>) {
  return <RequestView key={props.path} {...props} />;
}

function RequestView<T>({ path, label, children }: Props<T>) {
  const [result, setResult] = useState<{ data: T } | { error: string }>();
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    // Bound the entire operation, including session retrieval before fetch starts.
    const timer = setTimeout(() => {
      controller.abort();
      setResult({
        error: "Loading took too long. Check your connection or sign in again.",
      });
    }, 45000);
    // Unmount only detaches this view. Other pages may share the request.
    apiFetch<T>("/api/v1/" + path)
      .then((data) => {
        if (!controller.signal.aborted) setResult({ data });
      })
      .catch((error) => {
        if (!controller.signal.aborted)
          setResult({ error: error.message || "Request failed." });
      })
      .finally(() => clearTimeout(timer));
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [path, attempt]);
  if (result && "data" in result) return children(result.data);
  return (
    <div role="status" className={panel + " flex items-center gap-3 " + muted}>
      {!result ? (
        <>
          <RefreshCw className="animate-spin" size={17} />
          Loading {label}…
        </>
      ) : (
        <>
          <span>
            {label} · {result.error}
          </span>
          <button
            className={accent}
            onClick={() => {
              setResult(undefined);
              retry((n) => n + 1);
            }}
          >
            Retry
          </button>
        </>
      )}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className={panel + " " + muted}>{children}</p>;
}
