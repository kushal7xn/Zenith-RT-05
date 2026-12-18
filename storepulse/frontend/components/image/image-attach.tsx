"use client";

import { useEffect, useId, useRef, useState } from "react";
import { ImagePlus, Sparkles, Trash2, AlertTriangle } from "lucide-react";
import { getBrowserSession } from "@/lib/auth";
import { muted } from "@/components/dashboard/dashboard-data-page";

export type ImageClassificationResult = {
  success: boolean;
  input_type: "image_only" | "image" | "text_image" | "text_and_image" | "text_only" | "text";
  image_prediction?: {
    predicted_label?: string | null;
    label?: string | null;
    mapped_issue_type_id?: string | null;
    mapped_issue_type?: string | null;
    mapped_department?: string | null;
    relative_score?: number | null;
    score_margin?: number | null;
    is_rejected?: boolean;
    is_out_of_domain?: boolean;
    review_reason?: string | null;
  } | null;
  final_prediction?: {
    issue_type_id?: string | null;
    issue_type?: string | null;
    category?: string | null;
    department?: string | null;
    severity?: string | null;
    actionable?: boolean | number | null;
    safety_flag?: boolean | null;
    escalate?: boolean | null;
    decision_source?: string | null;
  } | null;
  review_required?: boolean;
  review_reason?: string | null;
  processing_status?: string | null;
  warnings?: string[];
};

const MAX_BYTES = 10 * 1024 * 1024;
const ACCEPTED = ".jpg,.jpeg,.png,.webp,.bmp";

export async function classifyFeedbackImage(params: {
  file: File;
  text?: string;
  store_id?: string;
  channel?: string;
}): Promise<ImageClassificationResult> {
  const { session } = await getBrowserSession();
  const base = (
    process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
  ).replace(/\/$/, "");
  const form = new FormData();
  form.append("file", params.file);
  if (params.text?.trim()) form.append("text", params.text.trim());
  if (params.store_id?.trim()) form.append("store_id", params.store_id.trim());
  if (params.channel?.trim()) form.append("channel", params.channel.trim());

  const headers: Record<string, string> = {};
  if (session?.access_token) {
    headers.Authorization = `Bearer ${session.access_token}`;
  }

  const res = await fetch(`${base}/api/v1/image/classify`, {
    method: "POST",
    headers,
    body: form,
    cache: "no-store",
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    const msg =
      payload?.error?.message ||
      (res.status === 413
        ? "Image exceeds 10 MB."
        : "Could not classify the image.");
    throw new Error(msg);
  }
  return payload.data as ImageClassificationResult;
}

export async function uploadFeedbackImage(
  feedbackId: string,
  file: File,
): Promise<string | null> {
  const { session } = await getBrowserSession();
  const base = (
    process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
  ).replace(/\/$/, "");
  const form = new FormData();
  form.append("file", file);
  const headers: Record<string, string> = {};
  if (session?.access_token) {
    headers.Authorization = `Bearer ${session.access_token}`;
  }
  const res = await fetch(
    `${base}/api/v1/image/upload/${encodeURIComponent(feedbackId)}`,
    {
      method: "POST",
      headers,
      body: form,
      cache: "no-store",
    },
  );
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    const msg =
      payload?.error?.message ||
      (res.status === 413
        ? "Image exceeds 10 MB."
        : "Could not save photo to Supabase Storage.");
    throw new Error(msg);
  }
  return (payload?.data?.image_url as string | null) ?? null;
}

export function ImageAnalysisSummary({
  result,
}: {
  result: ImageClassificationResult;
}) {
  const img = result.image_prediction;
  const final = result.final_prediction;
  const relScore =
    typeof img?.relative_score === "number"
      ? img.relative_score.toFixed(2)
      : null;

  return (
    <div
      className="grid gap-2 rounded-lg border border-light-outline bg-light-surface-container-low p-3 text-sm dark:border-dark-outline dark:bg-dark-surface-container-low"
      role="status"
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center gap-1 rounded-full bg-electric-blue/15 px-2.5 py-0.5 text-xs font-semibold text-light-primary dark:text-cyan">
          <Sparkles size={13} />
          Photo analysis
        </span>
        {result.review_required && (
          <span className="inline-flex items-center gap-1 rounded-full bg-warning/15 px-2.5 py-0.5 text-xs font-semibold text-amber-800 dark:text-amber-300">
            <AlertTriangle size={13} />
            Review required
          </span>
        )}
        {img?.is_out_of_domain && (
          <span className="rounded-full bg-critical/15 px-2.5 py-0.5 text-xs font-semibold text-critical">
            Out of domain
          </span>
        )}
        {!img?.is_out_of_domain && img?.is_rejected && (
          <span className="rounded-full bg-critical/15 px-2.5 py-0.5 text-xs font-semibold text-critical">
            Low confidence photo
          </span>
        )}
      </div>
      {(img?.predicted_label || img?.label) && (
        <p>
          <strong>Visual match:</strong> {img.predicted_label || img.label}
          {relScore ? (
            <span className={muted}> · relative score {relScore}</span>
          ) : null}
        </p>
      )}
      {(final?.category || final?.issue_type) && (
        <p>
          <strong>Mapped issue:</strong> {final.category || final.issue_type}{" "}
          <span className={muted}>
            ({final.issue_type_id} · {final.department}
            {final.severity ? ` · ${final.severity}` : ""})
          </span>
        </p>
      )}
      {result.review_reason && (
        <p className="text-xs text-amber-800 dark:text-amber-300">
          {result.review_reason}
        </p>
      )}
      {result.warnings?.length ? (
        <p className="text-xs text-critical">{result.warnings.join(" ")}</p>
      ) : null}
      <p className={"text-xs " + muted}>
        Attached photos are saved privately in Supabase Storage when you submit
        feedback. Relative CLIP scores rank visual similarity, not
        probabilities.
      </p>
    </div>
  );
}

export function ImageAttach({
  file,
  onChange,
  disabled,
  getContext,
  result,
  onResult,
}: {
  file: File | null;
  onChange: (file: File | null) => void;
  disabled?: boolean;
  getContext: () => { text?: string; store_id?: string; channel?: string };
  result: ImageClassificationResult | null;
  onResult: (res: ImageClassificationResult | null) => void;
}) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!file) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function pick(selected: File | undefined) {
    setError("");
    onResult(null);
    if (!selected) {
      onChange(null);
      return;
    }
    if (selected.size > MAX_BYTES) {
      setError("Image must be 10 MB or smaller.");
      if (inputRef.current) inputRef.current.value = "";
      return;
    }
    const ext = selected.name.split(".").pop()?.toLowerCase() ?? "";
    if (!["jpg", "jpeg", "png", "webp", "bmp"].includes(ext)) {
      setError("Choose a JPG, JPEG, PNG, WEBP, or BMP image.");
      if (inputRef.current) inputRef.current.value = "";
      return;
    }
    onChange(selected);
  }

  async function analyzeNow() {
    if (!file || busy) return;
    setError("");
    setBusy(true);
    try {
      const ctx = getContext();
      const data = await classifyFeedbackImage({ file, ...ctx });
      onResult(data);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Could not analyze the photo.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-3 rounded-lg border border-dashed border-light-outline p-4 dark:border-dark-outline">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <label
          htmlFor={inputId}
          className="inline-flex cursor-pointer items-center gap-2 font-medium"
        >
          <ImagePlus size={18} className="text-light-primary dark:text-cyan" />
          Attach photo <span className={muted + " font-normal"}>(optional)</span>
        </label>
        <input
          ref={inputRef}
          id={inputId}
          type="file"
          accept={ACCEPTED}
          disabled={disabled || busy}
          onChange={(e) => pick(e.target.files?.[0])}
          className="sr-only"
        />
        <div className="flex flex-wrap items-center gap-2">
          <label
            htmlFor={inputId}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-light-outline px-3 py-1.5 text-xs font-medium hover:border-light-primary dark:border-dark-outline dark:hover:border-cyan"
          >
            <ImagePlus size={14} />
            {file ? "Change photo" : "Choose photo"}
          </label>
          {file && (
            <>
              <button
                type="button"
                disabled={disabled || busy}
                onClick={analyzeNow}
                className="inline-flex items-center gap-1.5 rounded-full bg-light-primary/15 px-3 py-1.5 text-xs font-semibold text-light-primary disabled:opacity-50 dark:bg-cyan/15 dark:text-cyan"
              >
                <Sparkles size={14} />
                {busy ? "Analyzing…" : "Analyze photo"}
              </button>
              <button
                type="button"
                disabled={disabled || busy}
                onClick={() => {
                  onChange(null);
                  onResult(null);
                  setError("");
                  if (inputRef.current) inputRef.current.value = "";
                }}
                aria-label="Remove photo"
                className="inline-flex items-center gap-1 rounded-full border border-critical/40 px-2.5 py-1.5 text-xs text-critical disabled:opacity-50"
              >
                <Trash2 size={13} />
                Remove
              </button>
            </>
          )}
        </div>
      </div>
      {!file && (
        <p className={"text-xs " + muted}>
          JPG, PNG, WEBP, or BMP up to 10 MB. Saved privately in Supabase
          Storage and visible on store dashboards.
        </p>
      )}
      {file && previewUrl && (
        <div className="flex flex-wrap items-center gap-3">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={previewUrl}
            alt="Selected feedback preview"
            className="h-20 w-20 rounded-md border border-light-outline object-cover dark:border-dark-outline"
          />
          <div className="min-w-0 text-xs">
            <p className="truncate font-medium">{file.name}</p>
            <p className={muted}>{(file.size / 1024).toFixed(0)} KB</p>
          </div>
        </div>
      )}
      {error && (
        <p role="alert" className="text-xs text-critical">
          {error}
        </p>
      )}
      {result && <ImageAnalysisSummary result={result} />}
    </div>
  );
}
