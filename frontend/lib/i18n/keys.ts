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
 * Why the sign-in page shows a problem: stax.login.error.<code>; anything else
 * gets stax.login.error.other. The page reads ?error= (the demo's), ?notice=
 * (Sane's, after Google), and not_a_member (signed in without an invite).
 */
export const LOGIN_ERRORS = [
  "DemoNotReady",
  "not_a_member",
  "oauth_cancelled",
  "oauth_invalid",
  "oauth_rejected",
  "account_deleted",
] as const;

/** What a sign-in button shows when Sane refuses: stax.signIn.<code>. */
export const SIGN_IN_PROBLEMS = [
  "failed",
  "tooMany",
  "invalidEmail",
  "expired",
  "notAllowed",
] as const;
export type SignInProblem = (typeof SIGN_IN_PROBLEMS)[number];

