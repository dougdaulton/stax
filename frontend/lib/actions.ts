"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { serverApi } from "@/lib/api/server";

const SESSION_COOKIE = process.env.SESSION_COOKIE_NAME ?? "sane_session";

/** Revoke the backend session, drop the cookie, go to the login page. */
export async function signOut(): Promise<void> {
  await serverApi("/api/v1/auth/logout", { method: "POST", redirect: "manual" }).catch(() => {
    /* a 303 back to /login is the success case */
  });
  (await cookies()).delete(SESSION_COOKIE);
  redirect("/login");
}
