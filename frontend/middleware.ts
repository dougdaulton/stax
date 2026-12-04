import { NextRequest, NextResponse } from "next/server";

/**
 * A fast redirect for signed-out visitors. The real check is the Python
 * backend's, on every API call: a forged cookie gets past this redirect but
 * never past the backend.
 */
const PUBLIC_EXACT = new Set(["/", "/login", "/login/verify"]);
// /api/* is proxied to the backend, which does its own auth; /invite/* is
// where an invited person lands before they have an account.
const PUBLIC_PREFIXES = ["/api/", "/invite/"];

const SESSION_COOKIE = process.env.SESSION_COOKIE_NAME ?? "sane_session";

function isPublic(pathname: string): boolean {
  if (PUBLIC_EXACT.has(pathname)) return true;
  return PUBLIC_PREFIXES.some((p) => pathname.startsWith(p));
}

export function middleware(req: NextRequest): NextResponse {
  const { pathname } = req.nextUrl;
  if (isPublic(pathname) || req.cookies.get(SESSION_COOKIE)) {
    return NextResponse.next();
  }
  return NextResponse.redirect(new URL("/login", req.nextUrl.origin));
}

export const config = {
  // Skip Next internals, PWA assets, and common static files entirely.
  matcher: [
    "/((?!_next/static|_next/image|favicon\\.ico|manifest\\.webmanifest|manifest\\.json|icons/|sw\\.js|.*\\.(?:png|jpg|jpeg|gif|svg|ico|webp|css|js|map|txt|woff2?)$).*)",
  ],
};
