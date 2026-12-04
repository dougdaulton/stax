import { cookies } from "next/headers";
import { ApiError, type ApiErrorBody } from "./client";

/**
 * Server-side calls from React Server Components and server actions. They go
 * straight to the backend (API_INTERNAL_URL) and forward the visitor's cookies,
 * so the backend sees the same session the browser has.
 */
const INTERNAL_URL = (process.env.API_INTERNAL_URL ?? "http://localhost:8000").replace(
  /\/+$/,
  ""
);

type ServerApiOptions = Omit<RequestInit, "body"> & { body?: unknown };

export async function serverApi<T = unknown>(
  path: string,
  { body, headers, ...init }: ServerApiOptions = {}
): Promise<T> {
  const jar = await cookies();
  const res = await fetch(`${INTERNAL_URL}${path}`, {
    cache: "no-store",
    ...init,
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      cookie: jar.toString(),
      ...headers,
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 204) return undefined as T;
  const payload = await res.json().catch(() => ({}));
  if (!res.ok) {
    const env = (payload ?? {}) as Partial<ApiErrorBody>;
    throw new ApiError(res.status, env.error ?? "error", env.message ?? res.statusText);
  }
  return payload as T;
}
