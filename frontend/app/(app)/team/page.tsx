import { listPeople, listTeamsWithMembers } from "@/lib/teams";
import { requireOwner } from "@/lib/authz";

import { TeamManager } from "./team-manager";

export default async function TeamPage() {
  const user = await requireOwner(); // redirects non-admins to /dashboard

  const [people, teams] = await Promise.all([
    listPeople(),
    listTeamsWithMembers(),
  ]);

  return (
    <main className="w-full">
      <h1 className="mb-4 text-lg font-bold tracking-tight text-gray-900">
        Team
      </h1>
      <TeamManager people={people} teams={teams} selfId={user.id} />
    </main>
  );
}
