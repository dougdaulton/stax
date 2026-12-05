import { redirect } from "next/navigation";

import { ApiError } from "@/lib/api/client";
import { serverApi } from "@/lib/api/server";

/**
 * The signed-in person, from the backend's GET /api/v1/me.
 * Sane signs people in and holds the session (its httpOnly cookie); Stax says
 * who in the household that account is. Every rule (admin-only, owner of the
 * task, family circle) is enforced again by the backend on each call, so these
 * helpers only decide what a screen shows and where it redirects.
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

export type SignInState = {
  /** The household person, or null. */
  user: SessionUser | null;
  /** Signed in to Sane, but not one of the household's people (no invite). */
  notAMember: boolean;
};

export async function signInState(): Promise<SignInState> {
  try {
    return { user: await serverApi<SessionUser>("/api/v1/me"), notAMember: false };
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return { user: null, notAMember: false };
    if (err instanceof ApiError && err.code === "not_a_member") {
      return { user: null, notAMember: true };
    }
    throw err;
  }
}

/** The household person, or null (signed out, or signed in without a place). */
export async function getCurrentUser(): Promise<SessionUser | null> {
  return (await signInState()).user;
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

/** The sign-in methods Sane offers (GET /api/v1/auth/providers). */
type SaneProviders = { magic_link: boolean; oauth: string[] };

export type Providers = { google: boolean; email: boolean };

export async function signInProviders(): Promise<Providers> {
  const p = await serverApi<SaneProviders>("/api/v1/auth/providers");
  return { google: p.oauth.includes("google"), email: p.magic_link };
}

export type DemoPersona = { id: string; name: string | null; role: Role };

/** The demo's people to enter as, or null when this isn't a demo site. */
export async function demoPersonas(): Promise<DemoPersona[] | null> {
  try {
    return await serverApi<DemoPersona[]>("/api/v1/demo/people");
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}
