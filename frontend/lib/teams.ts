/**
 * Team and people data for server components. The rules and queries live in
 * the Python backend (`/api/v1/people`, `/api/v1/teams`); these are thin
 * `serverApi` wrappers that keep the old names and DTO shapes, so screens and
 * client components (which import only the types) didn't have to change.
 */
import { serverApi } from "@/lib/api/server";

export type TeamMemberDTO = {
  id: string;
  name: string | null;
  email: string | null;
};

export type TeamWithMembers = {
  id: string;
  name: string;
  members: TeamMemberDTO[];
};

export type PersonDTO = {
  id: string;
  name: string | null;
  email: string | null;
  phone: string | null;
  paymentMethod: "venmo" | "paypal" | "cashapp" | "zelle" | "cash" | null;
  role: "admin" | "captain" | "member";
  /** False once they've actually signed in; true = pre-approved, not yet joined. */
  pending: boolean;
};

export type AssigneeOptions = {
  users: { id: string; name: string | null; email: string | null }[];
  teams: { id: string; name: string; memberCount: number }[];
};

/** All teams (ordered by name) with their members. Admin only. */
export function listTeamsWithMembers(): Promise<TeamWithMembers[]> {
  return serverApi<TeamWithMembers[]>("/api/v1/teams");
}

/** Everyone not deactivated, with their role and whether they've signed in yet. Admin only. */
export function listPeople(): Promise<PersonDTO[]> {
  return serverApi<PersonDTO[]>("/api/v1/people");
}

/**
 * Where a captain may place work: themselves, their teammates and their teams.
 * A person may ask for their own; an admin for anyone's.
 */
export function getCaptainPlacements(captainId: string): Promise<AssigneeOptions> {
  return serverApi<AssigneeOptions>(
    `/api/v1/people/${encodeURIComponent(captainId)}/placements`
  );
}

/** Active members of one team (the split-to-individuals picker). Admin only. */
export function getTeamMembers(teamId: string): Promise<TeamMemberDTO[]> {
  return serverApi<TeamMemberDTO[]>(`/api/v1/teams/${encodeURIComponent(teamId)}/members`);
}

/** Every active person (admins included) plus all teams with member counts. Admin only. */
export function getAssignees(): Promise<AssigneeOptions> {
  return serverApi<AssigneeOptions>("/api/v1/people/assignees");
}
