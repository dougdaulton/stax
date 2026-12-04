import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../lib/api/client";

function respond(status: number, body?: unknown) {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(body === undefined ? null : JSON.stringify(body), { status })
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("sends JSON with the session cookie and returns the payload", async () => {
    const fetchMock = respond(200, { id: "t1" });
    await expect(
      api("/api/v1/tasks", { method: "POST", body: { title: "Mow lawn" } })
    ).resolves.toEqual({ id: "t1" });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/tasks");
    expect(init.credentials).toBe("include");
    expect(init.body).toBe(JSON.stringify({ title: "Mow lawn" }));
  });

  it("turns Sane's error envelope into an ApiError", async () => {
    respond(403, { error: "not_allowed", message: "Admins only" });
    const err = (await api("/api/v1/people").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(403);
    expect(err.code).toBe("not_allowed");
    expect(err.message).toBe("Admins only");
  });

  it("returns nothing for 204 No Content", async () => {
    respond(204);
    await expect(api("/api/v1/tasks/x", { method: "DELETE" })).resolves.toBeUndefined();
  });
});
