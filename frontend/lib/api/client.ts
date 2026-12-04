/**
 * Browser API client for the Python backend. Same `api<T>(path, init)` shape as
 * sane-core's client. Paths are `/api/v1/...`; Next.js rewrites `/api/*` to the
 * backend, so the session cookie stays same-origin. NEXT_PUBLIC_API_URL can
 * point the browser straight at the backend instead.
 */
const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "";

/** Sane's error envelope. */
export type ApiErrorBody = {
  error: string;
  message?: string;
  hint?: string;
  trace_id?: string;
};

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

type ApiOptions = Omit<RequestInit, "body"> & { body?: unknown };

export async function api<T = unknown>(
  path: string,
  { body, headers, ...init }: ApiOptions = {}
): Promise<T> {
  const url = path.startsWith("http") ? path : `${BASE_URL}${path}`;
  const res = await fetch(url, {
    cache: "no-store",
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      ...headers,
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 204) return undefined as T;
  const payload = await res.json().catch(() => ({}));
  if (!res.ok) {
    const env = (payload ?? {}) as Partial<ApiErrorBody>;
    throw new ApiError(
      res.status,
      env.error ?? "error",
      env.message ?? env.error ?? res.statusText
    );
  }
  return payload as T;
}
