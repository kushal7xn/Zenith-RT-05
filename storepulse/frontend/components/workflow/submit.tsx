"use client";
import {
  VoiceRecorder,
  VoiceText,
  type Draft,
} from "@/components/voice/voice-recorder";
import { FeedbackImage } from "@/components/image/feedback-image";
import {
  ImageAnalysisSummary,
  ImageAttach,
  classifyFeedbackImage,
  uploadFeedbackImage,
  type ImageClassificationResult,
} from "@/components/image/image-attach";
import { useRef, useState, type FormEvent } from "react";
import { apiFetch } from "@/lib/api/client";
import { dashboardCache } from "@/lib/api/read-cache";
import type { Store } from "@/lib/api/dashboard";
import {
  field,
  muted,
  panel,
  Live,
  Severity,
  pct,
  Empty,
} from "@/components/dashboard/dashboard-data-page";
import type { Account, Classification, Status, Submission } from "./types";
import { statuses } from "./types";

export const primary =
  "inline-flex items-center justify-center rounded-md bg-light-primary px-4 py-2 font-semibold text-white transition hover:brightness-110 disabled:opacity-50 dark:bg-cyan dark:text-primary-navy";
export function Badge({ status }: { status: Status }) {
  const tone =
    status === "solved"
      ? "bg-success/15 text-green-700 dark:text-green-300"
      : status === "reopened"
        ? "bg-critical/15 text-red-700 dark:text-red-300"
        : status === "pending_verification"
          ? "bg-warning/15 text-amber-800 dark:text-amber-300"
          : "bg-electric-blue/15 text-light-primary dark:text-cyan";
  return (
    <span
      className={
        "inline-block rounded-full px-3 py-1 text-xs font-semibold " + tone
      }
    >
      {statuses[status]}
    </span>
  );
}
export function Prediction({ data }: { data: Classification }) {
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <Severity level={data.severity} />
      <strong>{data.issue_type}</strong>
      <span className={muted}>
        {data.department} · {pct(data.confidence)} confidence
      </span>
      {!!data.actionable && <span>Actionable</span>}
      {data.safety_flag && (
        <span className="font-semibold text-critical">Safety</span>
      )}
      {data.escalate && <span>Escalation flagged</span>}
    </div>
  );
}

export function SubmitForm({
  account,
  onSaved,
}: {
  account: Account;
  onSaved: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [voice, setVoice] = useState<Draft | null>(null);
  const [recording, setRecording] = useState(false);
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [imageResult, setImageResult] = useState<ImageClassificationResult | null>(null);
  const [submittedImageResult, setSubmittedImageResult] =
    useState<ImageClassificationResult | null>(null);
  const [submittedImageUrl, setSubmittedImageUrl] = useState<string | null>(
    null,
  );
  const [photoWarning, setPhotoWarning] = useState("");
  const [result, setResult] = useState<Submission>();
  const formRef = useRef<HTMLFormElement>(null);
  const worker = ["staff", "manager"].includes(account.role);
  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || recording) return;
    const form = event.currentTarget;
    const body = Object.fromEntries(new FormData(form));
    if (voice) {
      if (
        !voice.original_transcript.trim() ||
        !voice.translated_text.trim() ||
        voice.translated_text.length > 5000 ||
        voice.original_transcript.length > 5000
      ) {
        setError("Check both transcript fields before submitting.");
        return;
      }
      Object.assign(body, voice, { feedback_text: voice.translated_text });
    }
    if (!String(body.feedback_text ?? "").trim()) {
      setError("Describe the issue before submitting, or use Analyze photo above for image-only checks.");
      return;
    }
    setError("");
    setBusy(true);
    try {
      let latestImageResult = imageResult;
      if (imageFile && !latestImageResult) {
        try {
          latestImageResult = await classifyFeedbackImage({
            file: imageFile,
            text: String(body.feedback_text ?? ""),
            store_id: String(body.store_id ?? ""),
            channel: String(body.channel ?? ""),
          });
        } catch {
          // Keep feedback submission working even if CLIP analysis fails transiently.
        }
      }
      const data = await apiFetch<Submission>("/api/v1/feedback/submit", {
        method: "POST",
        body: JSON.stringify(body),
      });
      let savedUrl: string | null = null;
      let uploadWarning = "";
      if (imageFile) {
        try {
          savedUrl = await uploadFeedbackImage(data.feedback_id, imageFile);
        } catch (err) {
          uploadWarning =
            err instanceof Error
              ? err.message
              : "Feedback saved, but photo upload failed.";
        }
      }
      dashboardCache.reset();
      setVoice(null);
      setImageFile(null);
      setImageResult(null);
      setSubmittedImageResult(latestImageResult);
      setSubmittedImageUrl(savedUrl);
      setPhotoWarning(uploadWarning);
      setResult(data);
      form.reset();
      onSaved();
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : "Could not confirm submission. Check your requests before retrying.",
      );
    } finally {
      setBusy(false);
    }
  }
  if (result)
    return (
      <section className={panel + " grid gap-4"} role="status">
        <div>
          <Badge status={result.resolution.status} />
        </div>
        <h2 className="font-headline text-title-lg">Feedback received</h2>
        <p className="break-all font-mono text-sm">{result.feedback_id}</p>
        {result.input_mode === "voice" && (
          <VoiceText data={result} text={result.translated_text || ""} />
        )}
        <Prediction data={result.classification} />
        {submittedImageUrl && (
          <FeedbackImage url={submittedImageUrl} alt="Uploaded feedback photo" />
        )}
        {photoWarning && (
          <p role="alert" className="text-xs text-critical">
            {photoWarning}
          </p>
        )}
        {submittedImageResult && (
          <ImageAnalysisSummary result={submittedImageResult} />
        )}
        <button
          className={field + " justify-self-start"}
          onClick={() => {
            setResult(undefined);
            setSubmittedImageResult(null);
            setSubmittedImageUrl(null);
            setPhotoWarning("");
          }}
        >
          Submit another
        </button>
      </section>
    );
  return (
    <Live<{ items: Store[] }> path="stores" label="Stores">
      {(data) => {
        const stores = data.items.filter(
          (s) => !worker || s.store_id === account.store_id,
        );
        if (!stores.length)
          return (
            <Empty>
              No store available. Ask an administrator to check your assignment.
            </Empty>
          );
        return (
          <form ref={formRef} onSubmit={send} className={panel}>
            <fieldset className="grid gap-4" disabled={busy}>
              <legend className="mb-4 font-headline text-title-lg">
                Submit feedback
              </legend>
              <div className="grid gap-4 sm:grid-cols-2">
                <label>
                  Store
                  <select
                    name="store_id"
                    className={field + " mt-1 w-full"}
                    required
                    defaultValue={stores.length === 1 ? stores[0].store_id : ""}
                  >
                    <option value="" disabled>
                      Choose a store
                    </option>
                    {stores.map((s) => (
                      <option key={s.store_id} value={s.store_id}>
                        {s.store_name} · {s.store_id}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Channel
                  <select
                    name="channel"
                    className={field + " mt-1 w-full"}
                    defaultValue={worker ? "staff_shift_note" : "in_app"}
                  >
                    <option value="in_app">In-app feedback</option>
                    <option value="online_review">Online review</option>
                    <option value="call_centre_ticket">Call centre</option>
                    {worker && (
                      <option value="staff_shift_note">Staff shift note</option>
                    )}
                  </select>
                </label>
              </div>
              <VoiceRecorder
                value={voice}
                onChange={setVoice}
                onBusy={setRecording}
                maxLength={5000}
              />
              <label hidden={!!voice}>
                What happened?
                <textarea
                  disabled={!!voice}
                  name="feedback_text"
                  required
                  maxLength={5000}
                  rows={5}
                  className={field + " mt-1 w-full"}
                  placeholder="Describe what happened and where in the store."
                />
              </label>
              <ImageAttach
                file={imageFile}
                onChange={setImageFile}
                disabled={busy || recording}
                result={imageResult}
                onResult={setImageResult}
                getContext={() => {
                  const fd = formRef.current
                    ? new FormData(formRef.current)
                    : null;
                  return {
                    text: voice
                      ? voice.translated_text
                      : String(fd?.get("feedback_text") ?? ""),
                    store_id: String(fd?.get("store_id") ?? ""),
                    channel: String(fd?.get("channel") ?? ""),
                  };
                }}
              />
              <p className={muted}>
                Feedback appears in shared store analytics. Leave out personal
                or payment details.
              </p>
              <button
                disabled={recording}
                className={primary + " justify-self-start"}
              >
                {busy ? "Classifying and saving…" : "Submit feedback"}
              </button>
              {error && (
                <p role="alert" className="text-critical">
                  {error}
                </p>
              )}
            </fieldset>
          </form>
        );
      }}
    </Live>
  );
}
