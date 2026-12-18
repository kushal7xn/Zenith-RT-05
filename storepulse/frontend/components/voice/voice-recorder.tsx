"use client";

import { useEffect, useRef, useState } from "react";
import { Mic, Square, Languages } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api/client";
import type { VoiceFields } from "@/components/workflow/types";

const languages: Record<string, string> = {
  auto: "Auto-detect",
  en: "English",
  te: "Telugu",
  hi: "Hindi",
  ta: "Tamil",
  kn: "Kannada",
  ml: "Malayalam",
  mr: "Marathi",
  bn: "Bengali",
  es: "Spanish",
  fr: "French",
};
const locales: Record<string, string> = {
  en: "en-IN",
  te: "te-IN",
  hi: "hi-IN",
  ta: "ta-IN",
  kn: "kn-IN",
  mr: "mr-IN",
  ml: "ml-IN",
  bn: "bn-IN",
  es: "es-ES",
  fr: "fr-FR",
};
const button =
  "inline-flex items-center gap-2 rounded-full border border-light-outline px-4 py-2 text-sm dark:border-dark-outline disabled:opacity-50";
const input =
  "mt-1 w-full rounded-md border border-light-outline bg-light-surface-container-low p-3 text-sm dark:border-dark-outline dark:bg-dark-surface-container-low";
const maxBytes = 10 * 1024 * 1024;
type Recognition = {
  lang: string;
  continuous: boolean;
  start(): void;
  stop(): void;
  abort(): void;
  onresult: (event: {
    results: ArrayLike<{ 0: { transcript: string } }>;
  }) => void;
  onend: () => void;
  onerror: () => void;
};
type SpeechWindow = Window & {
  SpeechRecognition?: new () => Recognition;
  webkitSpeechRecognition?: new () => Recognition;
};
type TextPair = {
  source_language: string;
  original_transcript: string;
  translated_text: string;
};
export type Draft = TextPair & { input_mode: "voice" };
const empty: Draft = {
  input_mode: "voice",
  source_language: "auto",
  original_transcript: "",
  translated_text: "",
};

export function VoiceText({ data, text }: { data: VoiceFields; text: string }) {
  const original = data.original_transcript;
  const english = data.translated_text || text;
  if (data.input_mode !== "voice")
    return <p className="whitespace-pre-wrap break-words">{text}</p>;
  return (
    <div className="grid gap-2">
      <span className="inline-flex w-fit items-center gap-1 rounded-full bg-electric-blue/10 px-2 py-1 text-xs text-light-primary dark:text-cyan">
        <Mic size={13} /> Voice ·{" "}
        {languages[data.source_language || ""] ||
          data.source_language ||
          "Unknown language"}
      </span>
      <p lang="en" className="whitespace-pre-wrap break-words">
        {english}
      </p>
      {original && original !== english && (
        <details>
          <summary className="cursor-pointer text-sm text-light-primary dark:text-cyan">
            View original transcript
          </summary>
          <p
            lang={data.source_language || undefined}
            className="mt-2 whitespace-pre-wrap break-words"
          >
            {original}
          </p>
        </details>
      )}
    </div>
  );
}

export function VoiceRecorder({
  value,
  onChange,
  maxLength,
  onBusy,
}: {
  onBusy: (busy: boolean) => void;
  value: Draft | null;
  onChange: (value: Draft | null) => void;
  maxLength: number;
}) {
  const [blob, setBlob] = useState<Blob>();
  const [url, setUrl] = useState("");
  const [phase, setPhase] = useState<
    "idle" | "starting" | "recording" | "dictating" | "processing"
  >("idle");
  const [seconds, setSeconds] = useState(0);
  const [hint, setHint] = useState("");
  const [fallback, setFallback] = useState(false);
  const recorder = useRef<MediaRecorder | null>(null);
  const speech = useRef<Recognition | null>(null);
  const mounted = useRef(false);
  const listening = phase === "recording" || phase === "dictating";
  const busy = phase !== "idle";
  useEffect(() => {
    onBusy(busy);
    return () => onBusy(false);
  }, [busy, onBusy]);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (recorder.current?.state === "recording") recorder.current.stop();
      recorder.current?.stream.getTracks().forEach((t) => t.stop());
      speech.current?.abort();
    };
  }, []);
  useEffect(() => {
    if (!blob) {
      setUrl("");
      return;
    }
    const next = URL.createObjectURL(blob);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [blob]);
  useEffect(() => {
    if (!listening) return;
    const start = Date.now();
    const timer = setInterval(
      () => setSeconds(Math.floor((Date.now() - start) / 1000)),
      500,
    );
    return () => clearInterval(timer);
  }, [listening]);
  if (!value)
    return (
      <button
        type="button"
        className={button + " justify-self-start"}
        onClick={() => {
          onChange(empty);
          setHint("");
          setFallback(false);
        }}
      >
        <Mic size={16} />
        Use voice
      </button>
    );
  const draft = value;
  const recognition = () => {
    const w = window as SpeechWindow;
    return w.SpeechRecognition || w.webkitSpeechRecognition;
  };
  const tooLong =
    draft.original_transcript.length > 5000 ||
    draft.translated_text.length > maxLength;
  const manual =
    "Enter the original transcript and English translation below, or switch to typing.";
  function stop() {
    if (recorder.current?.state === "recording") recorder.current.stop();
    speech.current?.stop();
  }
  async function record() {
    setHint("");
    setSeconds(0);
    setPhase("starting");
    let stream: MediaStream | undefined;
    try {
      const mime = ["audio/webm;codecs=opus", "audio/mp4"].find((t) =>
        window.MediaRecorder?.isTypeSupported(t),
      );
      if (!mime || !navigator.mediaDevices?.getUserMedia) throw new Error();
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mounted.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const rec = new MediaRecorder(stream, { mimeType: mime });
      recorder.current = rec;
      const parts: Blob[] = [];
      let bytes = 0,
        failed = false;
      rec.ondataavailable = (e) => {
        bytes += e.data.size;
        if (bytes > maxBytes) {
          if (rec.state === "recording") rec.stop();
        } else parts.push(e.data);
      };
      rec.onerror = () => {
        failed = true;
        rec.stream.getTracks().forEach((t) => t.stop());
      };
      rec.onstop = () => {
        rec.stream.getTracks().forEach((t) => t.stop());
        recorder.current = null;
        if (!mounted.current) return;
        setPhase("idle");
        if (bytes > maxBytes || failed || !bytes) {
          setHint(
            "Recording failed or exceeded 10 MB. Try a shorter recording.",
          );
          return;
        }
        setBlob(new Blob(parts, { type: mime }));
      };
      rec.start(500);
      setPhase("recording");
      setBlob(undefined);
      onChange({ ...empty, source_language: draft.source_language });
    } catch {
      stream?.getTracks().forEach((t) => t.stop());
      setPhase("idle");
      setFallback(true);
      setHint(
        "Microphone unavailable. Check site permissions and use HTTPS or localhost. " +
          manual,
      );
    }
  }
  function dictate() {
    const Engine = recognition();
    if (!Engine) return;
    try {
      const engine = new Engine();
      speech.current = engine;
      const lang =
        draft.source_language === "auto"
          ? navigator.language.split("-")[0]
          : draft.source_language;
      engine.lang = locales[draft.source_language] || navigator.language;
      engine.continuous = true;
      engine.onresult = (e) => {
        if (!mounted.current) return;
        const text = Array.from(e.results, (r) => r[0].transcript)
          .join(" ")
          .trim();
        onChange({
          ...draft,
          source_language: lang,
          original_transcript: text,
          translated_text: lang === "en" ? text : "",
        });
        setHint(
          lang === "en"
            ? "Review your dictation."
            : "Review the transcript and provide the English translation below.",
        );
      };
      engine.onerror = () => {
        if (mounted.current) setHint("Browser dictation failed. " + manual);
      };
      engine.onend = () => {
        speech.current = null;
        if (mounted.current) setPhase("idle");
      };
      engine.start();
      setSeconds(0);
      setPhase("dictating");
      setHint("Listening through browser dictation…");
    } catch {
      setPhase("idle");
      setHint(manual);
    }
  }
  async function processAudio(translateOnly = false) {
    setPhase("processing");
    setHint("");
    const form = new FormData();
    if (blob)
      form.append(
        "file",
        blob,
        blob.type.includes("mp4") ? "voice.mp4" : "voice.webm",
      );
    form.append("source_language", draft.source_language);
    form.append("target_language", "en");
    try {
      const data = await apiFetch<TextPair>(
        "/api/v1/voice/" +
          (translateOnly ? "translate-text" : "transcribe-and-translate"),
        {
          method: "POST",
          body: translateOnly
            ? JSON.stringify({
                text: draft.original_transcript,
                source_language: draft.source_language,
                target_language: "en",
              })
            : form,
        },
      );
      if (!mounted.current) return;
      onChange({
        input_mode: "voice",
        source_language: data.source_language,
        original_transcript: data.original_transcript,
        translated_text: data.translated_text,
      });
      setFallback(false);
      setHint("Review both fields before submitting.");
    } catch (e) {
      if (!mounted.current) return;
      if (e instanceof ApiError && e.status === 503) {
        setFallback(true);
        setHint(
          translateOnly
            ? "Cloud translation unavailable. Enter the English text manually."
            : recognition()
              ? "Cloud voice unavailable. Choose your language and dictate again using your browser."
              : "Cloud voice unavailable. This browser does not support dictation. " +
                manual,
        );
      } else setHint(e instanceof Error ? e.message : manual);
    } finally {
      if (mounted.current) setPhase("idle");
    }
  }
  return (
    <section className="grid gap-3 rounded-xl border border-light-outline p-4 dark:border-dark-outline">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <strong className="inline-flex items-center gap-2">
          <Mic size={16} />
          Voice
        </strong>
        <button
          type="button"
          className="text-sm text-light-primary dark:text-cyan"
          disabled={busy}
          onClick={() => {
            setBlob(undefined);
            onChange(null);
          }}
        >
          Discard voice · Use keyboard
        </button>
      </div>
      <label className="text-sm">
        Spoken language
        <select
          className={input}
          disabled={busy}
          value={draft.source_language}
          onChange={(e) =>
            onChange({ ...draft, source_language: e.target.value })
          }
        >
          {Object.entries(languages).map(([code, label]) => (
            <option key={code} value={code}>
              {label}
            </option>
          ))}
          {!languages[draft.source_language] && (
            <option value={draft.source_language}>
              {draft.source_language}
            </option>
          )}
        </select>
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={busy && !listening}
          onClick={listening ? stop : record}
          className={
            button +
            (listening
              ? " text-critical"
              : " text-light-primary dark:text-cyan")
          }
        >
          {listening ? (
            <>
              <Square size={15} />
              Stop · {String(Math.floor(seconds / 60)).padStart(2, "0")}:
              {String(seconds % 60).padStart(2, "0")}
            </>
          ) : (
            <>
              <Mic size={15} />
              {blob ? "Record again" : "Record"}
            </>
          )}
        </button>
        {fallback && recognition() && (
          <button
            type="button"
            disabled={busy}
            className={button}
            onClick={dictate}
          >
            Browser dictation
          </button>
        )}
      </div>
      {url && (
        <audio controls preload="metadata" className="w-full" src={url} />
      )}
      <p className="text-xs opacity-80">
        Up to 10 MB. Transcribing sends audio to the configured provider (Groq or OpenAI). Browser dictation may
        use your browser’s speech service. Only reviewed text is saved.
      </p>
      {blob && (
        <button
          type="button"
          disabled={busy}
          className={button + " justify-self-start"}
          onClick={() => processAudio()}
        >
          <Languages size={16} />
          Transcribe &amp; Translate
        </button>
      )}
      <div role="status" className="text-sm">
        <span className="mr-2 rounded-full bg-electric-blue/10 px-2 py-1 text-xs text-light-primary dark:text-cyan">
          {fallback ? "Browser / manual" : "Voice input"}
        </span>
        {phase === "processing"
          ? "Processing…"
          : phase === "starting"
            ? "Waiting for microphone…"
            : hint}
      </div>
      <label className="text-sm">
        Original Transcript
        <textarea
          className={input}
          rows={3}
          disabled={busy}
          maxLength={5000}
          required
          value={draft.original_transcript}
          onChange={(e) =>
            onChange({ ...draft, original_transcript: e.target.value })
          }
        />
      </label>
      <button
        type="button"
        disabled={busy || !draft.original_transcript.trim()}
        className={button + " justify-self-start"}
        onClick={() => processAudio(true)}
      >
        Translate text to English
      </button>
      <label className="text-sm">
        Translated (English)
        <textarea
          className={input}
          rows={3}
          disabled={busy}
          required
          maxLength={maxLength}
          value={draft.translated_text}
          onChange={(e) =>
            onChange({ ...draft, translated_text: e.target.value })
          }
        />
      </label>
      {tooLong && (
        <p role="alert">
          Shorten the original to 5,000 characters and the English text to{" "}
          {maxLength}.
        </p>
      )}
    </section>
  );
}
