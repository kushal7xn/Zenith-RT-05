import { dashboardCache } from "./read-cache";
type ApiEnvelope<T> = {
  success: boolean;
  data: T;
  message?: string;
  error?: { code: string; message: string };
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
  ) {
    super(message);
  }
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const baseUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body && !(init.body instanceof FormData))
    headers.set("Content-Type", "application/json");

  const { createClient } = await import("@/lib/supabase/client");
  const { data, error } = await createClient().auth.getSession();
  if (error || !data.session?.access_token) {
    throw new ApiError("Sign in again to load live data.", 401, "unauthorized");
  }
  headers.set("Authorization", `Bearer ${data.session.access_token}`);

  const request = () => send<T>(baseUrl, path, headers, init);
  if (init.method || init.body || init.signal || !path.startsWith("/api/v1/"))
    return request();
  return dashboardCache.read(data.session.user.id, path, request);
}

async function send<T>(
  baseUrl: string,
  path: string,
  headers: Headers,
  init: RequestInit,
): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(
    () => controller.abort(),
    path.startsWith("/api/v1/voice/") ? 100000 : 30000,
  );
  try {
    const response = await fetch(`${baseUrl.replace(/\/$/, "")}${path}`, {
      ...init,
      headers,
      signal: init.signal
        ? AbortSignal.any([init.signal, controller.signal])
        : controller.signal,
    });
    const body = (await response.json()) as ApiEnvelope<T>;
    if (!response.ok || !body.success || body.data == null) {
      throw new ApiError(
        body.error?.message ?? "The API request failed.",
        response.status,
        body.error?.code,
      );
    }
    return body.data;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("The API request timed out.", 408, "timeout");
    }
    throw new ApiError(
      "The backend is unavailable.",
      503,
      "backend_unavailable",
    );
  } finally {
    clearTimeout(timeout);
  }
}
