import { describe, expect, it } from "vitest";
import { ApiError } from "../lib/api/client";
import { toResult } from "../lib/action-result";

describe("toResult", () => {
  it("wraps a successful call", async () => {
    await expect(toResult(async () => 42)).resolves.toEqual({ ok: true, data: 42 });
  });

  it("shows the backend's message for a validation or permission error", async () => {
    const r = await toResult(async () => {
      throw new ApiError(422, "validation_error", "Title is required");
    });
    expect(r).toEqual({ ok: false, error: "Title is required" });
  });

  it("lets anything that isn't an API error escape", async () => {
    await expect(
      toResult(async () => {
        throw new TypeError("bug");
      })
    ).rejects.toThrow("bug");
  });
});
