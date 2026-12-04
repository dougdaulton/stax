import { redirect } from "next/navigation";

import { ApiError } from "@/lib/api/client";
import { serverApi } from "@/lib/api/server";

/**
 * The signed-in person, from the Python backend's GET /api/v1/auth/me.
 * Sessions are the backend's httpOnly cookie; every rule (admin-only, owner of
 * the task, family circle) is enforced again by the backend on each call, so
 * these helpers only decide what a screen shows and where it redirects.
 */
export type Role = "admin" | "captain" | "member";

export type SessionUser = {
  id: string;
  name: string | null;
  email: string | null;
  image: string | null;
  role: Role;
  phone: string | null;
  paymentMethod: string | null;
  paymentHandle: string | null;
  notifyPref: string;
  family: boolean;
  assistantEnabled: boolean;
};

export async function getCurrentUser(): Promise<SessionUser | null> {
  try {
    return await serverApi<SessionUser>("/api/v1/auth/me");
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return null;
    throw err;
  }
}

/** The signed-in person, or a redirect to /login. */
export async function requireUser(): Promise<SessionUser> {
  const user = await getCurrentUser();
  if (!user) redirect("/login");
  return user;
}

/** The signed-in person if they are an admin; otherwise a redirect. */
export async function requireAdmin(): Promise<SessionUser> {
  const user = await requireUser();
  if (user.role !== "admin") redirect("/dashboard");
  return user;
}

/** "Owner" is the former name for the admin role. */
export const requireOwner = requireAdmin;

/** Admins and captains may use the assistant (the backend checks again). */
export function userCanUseAssistant(user: { role?: string | null }): boolean {
  return user.role === "admin" || user.role === "captain";
}

export type Providers = { demo: boolean; google: boolean; email: boolean };

export function signInProviders(): Promise<Providers> {
  return serverApi<Providers>("/api/v1/auth/providers");
}

export type DemoPersona = { id: string; name: string | null; role: Role };

export function demoPersonas(): Promise<DemoPersona[]> {
  return serverApi<DemoPersona[]>("/api/v1/auth/demo/personas");
}
