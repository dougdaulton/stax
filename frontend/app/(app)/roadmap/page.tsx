import { requireUser } from "@/lib/authz";
import { getRoadmap } from "@/lib/roadmap";

import { RoadmapBoard } from "./roadmap-board";

export const metadata = { title: "Roadmap — Stax" };

export default async function RoadmapPage() {
  const user = await requireUser();
  const items = await getRoadmap();

  return (
    <main className="w-full">
      <h1 className="text-xl font-bold tracking-tight text-gray-900">Roadmap</h1>
      <p className="mt-0.5 text-sm text-gray-500">
        What&apos;s coming to Stax. Vote ideas up or down, or suggest your own.
      </p>
      <div className="mt-5">
        <RoadmapBoard items={items} isAdmin={user.role === "admin"} />
      </div>
    </main>
  );
}
