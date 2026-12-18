"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { useSearchParams } from "next/navigation";
import { ApiError, apiFetch } from "@/lib/api/client";
import { dashboardCache } from "@/lib/api/read-cache";
import { createClient } from "@/lib/supabase/client";
import { matches, destinations, type Portal } from "@/lib/portals";
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  Eye,
  EyeOff,
  LockKeyhole,
  Mail,
  ShieldCheck,
  Sun,
  Moon,
} from "lucide-react";
import { useTheme } from "@/components/theme-provider";
import {
  sendPasswordReset,
  signInWithGoogle,
  signInWithPassword,
} from "@/lib/auth";

export default function RoleLogin({ portal }: { portal: Portal }) {
  const params = useSearchParams();
  const [register, setRegister] = useState(false);
  const [stores, setStores] = useState<
    { store_id: string; store_name: string; manager_assigned?: boolean }[]
  >([]);
  const [store, setStore] = useState("");
  const needsStore = portal === "staff" || portal === "manager";
  const action =
    portal === "manager"
      ? "Request Manager Access"
      : portal === "staff"
        ? "Request Staff Access"
        : "Sign Up";
  const [status, setStatus] = useState(params.get("status"));
  const [busy, setBusy] = useState(false);
  const { theme, toggleTheme } = useTheme();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState(
    params.get("error") === "store"
      ? "No store is assigned. Contact the Company Owner."
      : params.get("error") === "role"
        ? "This account belongs to another portal. Choose the correct role."
        : params.has("error")
          ? "Unable to verify the account. Try again."
          : "",
  );
  const [message, setMessage] = useState("");

  async function switchMode() {
    setError("");
    setMessage("");
    setStatus(null);
    setStore("");
    setRegister(!register);
    if (register || !needsStore) return;
    setBusy(true);
    try {
      const base = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
      const res = await fetch(
        base.replace(/\/$/, "") +
          "/api/v1/stores" +
          (portal === "manager" ? "?manager_availability=true" : ""),
        {
          cache: "no-store",
          signal: AbortSignal.timeout(15000),
        },
      );
      const result = await res.json();
      if (!res.ok || !result.data?.items?.length) throw new Error();
      if (
        portal === "manager" &&
        result.data.items.some(
          (s: { manager_assigned?: boolean }) =>
            typeof s.manager_assigned !== "boolean",
        )
      )
        throw new Error();
      setStores(result.data.items);
    } catch {
      setStores([]);
      setError(
        "Could not load stores. Return to sign in and retry Request Access.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setStatus(null);
    setError("");
    setMessage("");

    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError("Please enter a valid work email address.");
      return;
    }

    if (password.length < 6) {
      setError("Password must be at least 6 characters.");
      return;
    }

    setBusy(true);
    try {
      if (register && portal !== "owner") {
        if (
          needsStore &&
          !stores.some((s) => s.store_id === store && !s.manager_assigned)
        ) {
          setError("Choose your store first.");
          return;
        }
        const { data, error } = await createClient().auth.signUp({
          email: email.trim(),
          password,
          options: {
            data: needsStore
              ? { requested_role: portal, requested_store_id: store }
              : { requested_role: "customer" },
            emailRedirectTo:
              window.location.origin +
              "/auth/callback?next=" +
              encodeURIComponent(destinations[portal]),
          },
        });
        if (error) {
          setError(error.message);
          return;
        }
        if (data.user?.identities?.length === 0) {
          setError(
            "No new request was created. If you already have an account, sign in or contact your administrator.",
          );
          return;
        }
        if (!data.session) {
          setRegister(false);
          setPassword("");
          setMessage(
            portal === "manager"
              ? "Check your email to confirm your address. The Company Owner must approve your request."
              : portal === "staff"
                ? "Check your email to confirm your address. Staff access also requires manager approval."
                : "Check your email to confirm your address, then sign in.",
          );
          return;
        }
      } else {
        const { error: authError } = await signInWithPassword(
          email.trim(),
          password,
        );
        if (authError) {
          setError(authError.message);
          return;
        }
      }
      dashboardCache.reset();
      const profile = await apiFetch<{ role: string }>("/api/v1/profile", {
        method: "GET",
        cache: "no-store",
      });
      if (!matches(portal, profile.role)) {
        await createClient().auth.signOut({ scope: "local" });
        setError(
          "This account belongs to another portal. Choose the correct role.",
        );
        return;
      }
      window.location.replace(destinations[portal]);
    } catch (e) {
      const client = createClient();
      let pendingMismatch = false;
      if (
        e instanceof ApiError &&
        (e.code === "account_pending" || e.code === "account_rejected")
      ) {
        const {
          data: { session },
        } = await client.auth.getSession();
        if (session) {
          const { data } = await client
            .from("profiles")
            .select("role,store_id")
            .eq("id", session.user.id)
            .maybeSingle();
          pendingMismatch =
            !data ||
            !matches(portal, data.role) ||
            (register && needsStore && data.store_id !== store);
        }
      }
      await client.auth.signOut({ scope: "local" });
      if (
        e instanceof ApiError &&
        (e.code === "account_pending" || e.code === "account_rejected")
      ) {
        setRegister(false);
        setPassword("");
        if (pendingMismatch) {
          setError(
            "This account is registered for another role or store. Ask the Company Owner to check your request.",
          );
          return;
        }
        setStatus(e.code === "account_pending" ? "pending" : "rejected");
        return;
      }
      setError(
        "Could not verify your role. Check the API connection and try again.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function recoverPassword() {
    setError("");
    setMessage("");
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError("Enter your work email before requesting recovery.");
      return;
    }
    const { error: authError } = await sendPasswordReset(
      email.trim(),
      destinations[portal],
    );
    if (authError) {
      setError(authError.message);
      return;
    }
    setMessage("Password recovery email sent.");
  }

  async function continueWithGoogle() {
    setError("");
    setMessage("");
    const { error: authError } = await signInWithGoogle(destinations[portal]);
    if (authError) {
      setError(authError.message);
    }
  }

  return (
    <div className="grid min-h-screen grid-cols-1 bg-light-surface font-body text-light-on-surface dark:bg-dark-surface dark:text-dark-on-surface lg:grid-cols-12">
      <aside className="relative flex min-h-[380px] flex-col justify-between overflow-hidden border-b border-dark-outline bg-dark-surface p-gutter-lg text-dark-on-surface dark:border-dark-outline md:p-gutter-xl lg:col-span-6 lg:min-h-screen lg:border-b-0 lg:border-r">
        <div
          aria-hidden="true"
          className="bg-telemetry-grid pointer-events-none absolute inset-0 opacity-80"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -left-32 -top-32 h-96 w-96 rounded-full bg-electric-blue/20 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-32 -right-32 h-96 w-96 rounded-full bg-purple/20 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 flex items-center justify-center opacity-40"
        >
          <svg viewBox="0 0 360 360" className="h-72 w-72" fill="none">
            <circle
              cx="180"
              cy="180"
              r="130"
              stroke="#3B82F6"
              strokeWidth="1.5"
              strokeDasharray="6 6"
            />
            <circle
              cx="180"
              cy="180"
              r="88"
              stroke="#22D3EE"
              strokeWidth="1.5"
            />
            <circle cx="180" cy="180" r="44" stroke="#8B5CF6" strokeWidth="2" />
            <circle cx="180" cy="50" r="5" fill="#22D3EE" />
            <circle cx="290" cy="226" r="5" fill="#3B82F6" />
            <circle cx="75" cy="254" r="5" fill="#8B5CF6" />
          </svg>
        </div>

        <div className="relative z-10 flex items-center justify-between gap-gutter-md">
          <Link
            href="/"
            className="flex items-center gap-gutter-sm rounded-full pr-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan"
          >
            <span className="flex h-10 w-10 items-center justify-center rounded-full bg-dark-primary text-dark-on-primary shadow-lg shadow-electric-blue/30">
              <Activity size={21} />
            </span>
            <span className="font-headline text-title-lg">StorePulse</span>
          </Link>
          <span
            role="status"
            className="inline-flex items-center gap-gutter-sm rounded-full border border-dark-outline bg-dark-surface-container px-3 py-1 font-mono text-mono-sm text-dark-on-surface-variant"
          >
            Supabase connected
          </span>
        </div>

        <div className="relative z-10 my-auto flex max-w-lg flex-col gap-gutter-md py-gutter-xl">
          <span className="font-mono text-mono-sm uppercase tracking-wider text-cyan">
            Enterprise Intelligence Console
          </span>
          <h1 className="text-balance font-headline text-display-md-mobile md:text-display-md">
            Command every store signal from one place.
          </h1>
          <p className="text-pretty font-body text-body-lg text-dark-on-surface-variant">
            Sign in with your Supabase account to access the StorePulse
            intelligence workspace.
          </p>
        </div>

        <div className="relative z-10 flex max-w-md items-center justify-between gap-gutter-md rounded-lg border border-dark-outline bg-dark-surface-container/80 p-gutter-md backdrop-blur-xl">
          <div className="flex items-center gap-gutter-md">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-dark-primary-container text-cyan">
              <ShieldCheck size={20} />
            </span>
            <div>
              <p className="font-body text-label-lg">Secure session</p>
              <p className="font-mono text-mono-sm text-dark-on-surface-variant">
                Authentication is managed by Supabase
              </p>
            </div>
          </div>
        </div>
      </aside>

      <main className="flex flex-col justify-between bg-light-surface p-gutter-lg dark:bg-dark-surface md:p-gutter-xl lg:col-span-6">
        <header className="mx-auto flex w-full max-w-md items-center justify-between gap-gutter-md">
          <Link
            href="/login"
            className="inline-flex items-center gap-gutter-sm rounded-full px-2 py-1 font-body text-label-lg text-light-on-surface-variant transition-colors hover:text-light-primary dark:text-dark-on-surface-variant dark:hover:text-cyan"
          >
            <ArrowLeft size={18} />
            Change role
          </Link>
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
            className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-light-outline bg-light-surface-container text-light-on-surface transition-transform hover:scale-105 dark:border-dark-outline dark:bg-dark-surface-container dark:text-dark-on-surface"
          >
            {theme === "dark" ? <Sun size={19} /> : <Moon size={19} />}
          </button>
        </header>

        <section
          aria-labelledby="login-heading"
          className="mx-auto my-auto w-full max-w-md py-gutter-xl"
        >
          <div className="flex flex-col gap-gutter-lg rounded-xl border border-light-outline bg-light-surface-container p-gutter-lg shadow-xl shadow-primary-navy/5 dark:border-dark-outline dark:bg-dark-surface-container dark:shadow-primary-navy/40 md:p-gutter-xl">
            <div className="flex flex-col gap-gutter-xs">
              <h2
                id="login-heading"
                className="font-headline text-headline-lg-mobile md:text-headline-lg"
              >
                {register ? (
                  action
                ) : (
                  <>
                    <span className="capitalize">
                      {portal === "owner" ? "Company Owner" : portal}
                    </span>{" "}
                    sign in
                  </>
                )}
              </h2>
              <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
                {portal === "owner"
                  ? "Company Owner access is provisioned directly by the site creator."
                  : register
                    ? portal === "manager"
                      ? "Choose a vacant store. The Company Owner will review your request."
                      : portal === "staff"
                        ? "Choose your store. Your manager will review your request."
                        : "Create a customer account to submit and track feedback."
                    : "Enter your email and password."}
              </p>
            </div>

            {portal !== "owner" && (
              <div className="flex rounded-full border border-light-outline p-1 dark:border-dark-outline">
                {["Login", portal === "staff" ? "Request Access" : action].map(
                  (label, i) => (
                    <button
                      key={label}
                      type="button"
                      aria-pressed={register === Boolean(i)}
                      disabled={busy}
                      onClick={() => {
                        if (register !== Boolean(i)) void switchMode();
                      }}
                      className={
                        "flex-1 rounded-full py-2 text-label-lg " +
                        (register === Boolean(i)
                          ? "bg-electric-blue/15 text-light-primary dark:text-cyan"
                          : "")
                      }
                    >
                      {label}
                    </button>
                  ),
                )}
              </div>
            )}
            {(status === "pending" || status === "rejected") && (
              <div
                role="status"
                className="rounded-xl border border-dark-outline bg-electric-blue/10 p-4"
              >
                <h3 className="font-headline text-lg">
                  {status === "pending"
                    ? portal === "manager"
                      ? "Pending Owner Approval"
                      : "Account pending approval"
                    : "Account rejected"}
                </h3>
                <p className="mt-1 text-sm">
                  {status === "pending"
                    ? "Your account is awaiting approval. Sign in again after approval."
                    : "Access was declined. Contact your store manager or HQ for help."}
                </p>
              </div>
            )}
            {error && (
              <div
                role="alert"
                className="flex items-center gap-gutter-sm rounded-md border border-critical/40 bg-critical/10 px-gutter-md py-3 font-body text-label-sm text-critical"
              >
                <ShieldCheck size={17} />
                {error}
              </div>
            )}
            {message && (
              <div
                role="status"
                className="flex items-center gap-gutter-sm rounded-md border border-light-primary/30 bg-light-primary/10 px-gutter-md py-3 font-body text-label-sm text-light-primary dark:border-cyan/30 dark:bg-cyan/10 dark:text-cyan"
              >
                {message}
              </div>
            )}

            <form
              noValidate
              onSubmit={submit}
              className="flex flex-col gap-gutter-md"
            >
              <div className="flex flex-col gap-gutter-xs">
                {register && needsStore && (
                  <label className="grid gap-2 pb-3 text-label-lg">
                    Store
                    <select
                      required
                      disabled={busy}
                      value={store}
                      onChange={(e) => setStore(e.target.value)}
                      className="rounded-md border border-light-outline bg-light-surface-container-low p-3 dark:border-dark-outline dark:bg-dark-surface-container-low"
                    >
                      <option value="">Select your store</option>
                      {stores.map((s) => (
                        <option
                          disabled={s.manager_assigned}
                          key={s.store_id}
                          value={s.store_id}
                        >
                          {s.store_name} · {s.store_id}
                          {portal === "manager"
                            ? s.manager_assigned
                              ? " · Manager assigned — unavailable"
                              : " · Vacant"
                            : ""}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <label
                  htmlFor="email-input"
                  className="font-body text-label-lg"
                >
                  Email
                </label>
                <div className="relative">
                  <Mail
                    size={18}
                    className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-light-on-surface-variant dark:text-dark-on-surface-variant"
                  />
                  <input
                    id="email-input"
                    name="email"
                    type="email"
                    autoComplete="email"
                    required
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                    placeholder="name@company.com"
                    className="input-glow w-full rounded-md border border-light-outline bg-light-surface-container-low py-3 pl-10 pr-4 font-body text-body-md text-light-on-surface placeholder:text-light-on-surface-variant/60 focus:border-light-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan dark:border-dark-outline dark:bg-dark-surface-container-low dark:text-dark-on-surface dark:placeholder:text-dark-on-surface-variant/60 dark:focus:border-cyan"
                  />
                </div>
              </div>

              <div className="flex flex-col gap-gutter-xs">
                <label
                  htmlFor="password-input"
                  className="font-body text-label-lg"
                >
                  Password
                </label>
                <div className="relative">
                  <LockKeyhole
                    size={18}
                    className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-light-on-surface-variant dark:text-dark-on-surface-variant"
                  />
                  <input
                    id="password-input"
                    name="password"
                    type={showPassword ? "text" : "password"}
                    autoComplete={
                      register ? "new-password" : "current-password"
                    }
                    required
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    placeholder="Enter your password"
                    className="input-glow w-full rounded-md border border-light-outline bg-light-surface-container-low py-3 pl-10 pr-11 font-body text-body-md text-light-on-surface placeholder:text-light-on-surface-variant/60 focus:border-light-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan dark:border-dark-outline dark:bg-dark-surface-container-low dark:text-dark-on-surface dark:placeholder:text-dark-on-surface-variant/60 dark:focus:border-cyan"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((value) => !value)}
                    aria-label={
                      showPassword ? "Hide password" : "Show password"
                    }
                    aria-pressed={showPassword}
                    className="absolute right-3 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-full text-light-on-surface-variant hover:text-light-on-surface dark:text-dark-on-surface-variant dark:hover:text-dark-on-surface"
                  >
                    {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                  </button>
                </div>
              </div>

              {!register && (
                <div className="flex items-center justify-between gap-gutter-sm pt-gutter-xs">
                  <label className="inline-flex cursor-pointer select-none items-center gap-gutter-sm">
                    <input
                      type="checkbox"
                      checked={remember}
                      onChange={(event) => setRemember(event.target.checked)}
                      className="h-4 w-4 rounded-sm border-light-outline bg-light-surface-container-low text-light-primary focus:ring-cyan dark:border-dark-outline dark:bg-dark-surface-container-low dark:text-dark-primary"
                    />
                    <span className="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                      Remember me for 30 days
                    </span>
                  </label>
                  <button
                    type="button"
                    onClick={recoverPassword}
                    className="rounded font-body text-label-sm text-light-primary hover:underline dark:text-cyan"
                  >
                    Forgot password?
                  </button>
                </div>
              )}

              <button
                disabled={busy || (register && needsStore && !store)}
                type="submit"
                className="mt-gutter-sm inline-flex w-full items-center justify-center gap-gutter-sm rounded-full bg-light-primary px-gutter-lg py-3.5 font-body text-label-lg text-light-on-primary shadow-lg shadow-electric-blue/25 transition-transform hover:scale-[1.01] active:scale-[0.98] dark:bg-dark-primary dark:text-dark-on-primary"
              >
                {busy
                  ? "Checking account…"
                  : register
                    ? action
                    : "Sign in to StorePulse"}{" "}
                <ArrowRight size={18} />
              </button>
            </form>

            {portal === "customer" && (
              <>
                {" "}
                <div
                  className="flex items-center gap-gutter-sm"
                  aria-label="Alternative sign-in"
                >
                  <span className="h-px flex-1 bg-light-outline dark:bg-dark-outline" />
                  <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    or
                  </span>
                  <span className="h-px flex-1 bg-light-outline dark:bg-dark-outline" />
                </div>
                <button
                  type="button"
                  onClick={continueWithGoogle}
                  className="inline-flex w-full items-center justify-center gap-gutter-sm rounded-full border border-light-outline bg-light-surface-container-low px-gutter-lg py-3.5 font-body text-label-lg text-light-on-surface shadow-sm transition-transform hover:scale-[1.01] active:scale-[0.98] dark:border-dark-outline dark:bg-dark-surface-container-low dark:text-dark-on-surface"
                >
                  Continue with Google
                </button>
              </>
            )}

            <div className="flex items-center justify-between gap-gutter-sm border-t border-light-outline/70 pt-gutter-md dark:border-dark-outline/70">
              <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                Supabase-authenticated session
              </span>
            </div>
          </div>
        </section>

        <footer className="mx-auto w-full max-w-md text-center">
          <p className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Session cookies are managed securely by Supabase.
          </p>
        </footer>
      </main>
    </div>
  );
}
