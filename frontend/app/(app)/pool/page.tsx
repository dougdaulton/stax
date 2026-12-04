/**
 * THE POOL (v2 block 3) — the open job board. Owner flags master-list
 * tasks as kind "pool"; anyone signed in can browse, multi-select, and
 * send a claim request. Owners see the pending-requests review queue
 * above the board.
 */
import { requireUser } from "@/lib/authz";
import { getMyClaims, getPendingClaims, getPoolTasks } from "@/lib/pool";

import { ClaimsPanel } from "./claims-panel";
import { MyClaimBanner, PoolBoard } from "./pool-board";

export const metadata = { title: "The Pool — Stax" };

export default async function PoolPage() {
  const user = await requireUser();
  const isOwner = user.role === "admin";

  const [poolTasks, myClaims, pendingClaims] = await Promise.all([
    getPoolTasks(),
    getMyClaims(user.id),
    isOwner ? getPendingClaims() : Promise.resolve([]),
  ]);

  const myPending = myClaims.find((c) => c.status === "pending") ?? null;

  return (
    <main className="w-full">
      <h1 className="text-xl font-bold tracking-tight text-gray-900">
        The Pool
      </h1>
      <p className="mt-1 text-sm text-gray-500">
        Open jobs — pick what you want and send a request.
      </p>

      {isOwner ? <ClaimsPanel claims={pendingClaims} /> : null}

      {myPending ? <MyClaimBanner claim={myPending} /> : null}

      <PoolBoard tasks={poolTasks} canClaim={myPending == null} />
    </main>
  );
}
