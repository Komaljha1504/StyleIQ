import { afterEach, describe, expect, it, vi } from "vitest";
import { inr, pct } from "../utils/format";
import { api, ApiError, errorMessage, setUnauthorizedHandler } from "./api";

afterEach(() => {
  vi.restoreAllMocks();
  setUnauthorizedHandler(null);
});

describe("api client", () => {
  it("parses the backend error envelope into ApiError", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ error: { code: "not_found", message: "Item not found", details: {} } }), { status: 404 }),
    );
    const err = await api.get<never>("/wardrobe/items/x").catch((e: unknown) => e as ApiError);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(404);
    expect(err.code).toBe("not_found");
    expect(errorMessage(err)).toBe("Item not found");
  });

  it("surfaces field validation messages", () => {
    const err = new ApiError(422, "validation_error", "Request validation failed", {
      errors: [{ loc: ["body", "password"], msg: "Value error, Use at least 8 characters including a letter and a number" }],
    });
    expect(errorMessage(err)).toBe("Use at least 8 characters including a letter and a number");
  });

  it("calls the unauthorized handler on 401", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ error: { code: "unauthorized", message: "x", details: {} } }), { status: 401 }));
    await api.get("/profile").catch(() => undefined);
    expect(handler).toHaveBeenCalledOnce();
  });

  it("reports network failures clearly", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    const err = await api.get<never>("/health").catch((e: unknown) => e as ApiError);
    expect(err.code).toBe("network_error");
  });

  it("does not send the CSRF header on GET", async () => {
    const f = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}", { status: 200 }));
    await api.get("/health");
    expect((f.mock.calls[0][1]?.headers as Record<string, string>)["X-StyleIQ-Client"]).toBeUndefined();
  });
});

describe("formatting", () => {
  it("formats INR and percentages", () => {
    expect(inr(3000)).toBe("₹3,000");
    expect(inr(125000)).toBe("₹1,25,000");
    expect(pct(0.823)).toBe("82%");
    expect(inr(null)).toBe("—");
  });
});
