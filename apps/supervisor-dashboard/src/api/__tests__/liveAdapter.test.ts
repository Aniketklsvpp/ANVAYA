import { describe, expect, it } from "vitest";
import { BackendApiError, LiveSupervisorAdapter } from "../liveAdapter";

describe("LiveSupervisorAdapter", () => {
  it("fails clearly when live configuration is missing", () => {
    expect(
      () =>
        new LiveSupervisorAdapter({
          baseUrl: "",
          token: "",
          hospitalId: "",
        }),
    ).toThrow(BackendApiError);
  });

  it("fetches snapshots with tenant headers and never falls back to demo data on error", async () => {
    const seenAuth: string[] = [];
    const mockFetch: typeof fetch = async (input) => {
      const req = input as Request;
      seenAuth.push(req.headers.get("Authorization") ?? "");
      return new Response(
        JSON.stringify({
          error: {
            code: "UNAUTHORIZED",
            message: "Invalid supervisor token",
            request_id: "req-1",
            timestamp: "2026-12-01T00:00:00Z",
          },
        }),
        { status: 401, headers: { "Content-Type": "application/json" } },
      );
    };

    const adapter = new LiveSupervisorAdapter({
      baseUrl: "http://localhost:8000/api/v1",
      token: "sup-jwt",
      hospitalId: "11111111-1111-1111-1111-111111111111",
      fetchImpl: mockFetch,
    });

    await expect(adapter.fetchSnapshot()).rejects.toThrow("Invalid supervisor token");
    expect(seenAuth[0]).toBe("Bearer sup-jwt");
  });
});

