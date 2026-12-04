import { AppShell } from "@/components/app-shell";
import { requireUser } from "@/lib/authz";

export default async function AppLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  const user = await requireUser();
  // The backend decides both flags: the Family circle, and whether the
  // assistant is configured and this person may use it.
  return (
    <AppShell role={user.role} family={user.family} aiEnabled={user.assistantEnabled}>
      {children}
    </AppShell>
  );
}
