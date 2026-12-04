import { redirect } from "next/navigation";

import { requireUser } from "@/lib/authz";

/**
 * The old welcome/dashboard is gone — everyone lands on their working list:
 * admins on the master Tasks list, everyone else on their Jobs. Kept as a
 * redirector so existing links to /dashboard (and post-login redirects) resolve.
 */
export default async function DashboardPage() {
  const user = await requireUser();
  redirect(user.role === "admin" ? "/tasks" : "/jobs");
}
