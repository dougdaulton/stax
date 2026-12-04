/**
 * Ids whose words the screens look up by building a key (`stax.nav.${id}`),
 * so a test can check each one has a string in messages/en.json.
 */

/** Navigation items: stax.nav.<id>. */
export const NAV_LABELS = [
  "tasks",
  "projects",
  "workdays",
  "calendar",
  "pool",
  "team",
  "roadmap",
  "patterns",
  "matrix",
  "settings",
  "jobs",
  "earnings",
  "chores",
  "assistant",
] as const;
export type NavLabel = (typeof NAV_LABELS)[number];

/** The layout switcher's modes: stax.viewMode.<mode>. */
export const VIEW_MODES = ["auto", "phone", "tablet", "desktop"] as const;

/** Roles: stax.role.<role>. */
export const ROLES = ["admin", "captain", "member"] as const;

/**
 * The ?error= codes the backend sends the sign-in page back with:
 * stax.login.error.<code>; anything else gets stax.login.error.other.
 */
export const LOGIN_ERRORS = [
  "AccessDenied",
  "Verification",
  "OAuthCallback",
  "RateLimited",
  "InvalidEmail",
  "DemoAuth",
  "DemoNotReady",
] as const;

/** The invite page's ?error= codes: stax.invite.error.<code>, else .other. */
export const INVITE_ERRORS = ["InvalidEmail", "RateLimited"] as const;
