import { describe, expect, it } from "vitest";
import { connectRealtimeSse, parseSseBuffer } from "../sseClient";
import type { ConnectionState, ContractRealtimeEvent } from "../../types/supervisor";

function makeChunkStream(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  let idx = 0;
  return new ReadableStream<Uint8Array>({
    pull(controller) {
      if (idx < chunks.length) {
        controller.enqueue(encoder.encode(chunks[idx]));
        idx += 1;
      } else {
        controller.close();
      }
    },
  });
}

describe("parseSseBuffer", () => {
  it("parses valid event messages, multiple events in one chunk, and heartbeats", () => {
    const frames: Array<{ id?: string; event?: string; data: string }> = [];
    let heartbeats = 0;

    const raw = [
      ": heartbeat\n\n",
      'id: evt-1\nevent: call.started\ndata: {"event_id":"evt-1","event_type":"call.started","hospital_id":"h1","occurred_at":"2026-12-01T00:00:00Z","payload":{"call_id":"c1"}}\n\n',
      'id: evt-2\nevent: escalation.created\ndata: {"event_id":"evt-2","event_type":"escalation.created","hospital_id":"h1","occurred_at":"2026-12-01T00:00:05Z","payload":{"escalation_id":"e1"}}\n\n',
    ].join("");

    const rem = parseSseBuffer(raw, {
      onFrame: (f) => frames.push(f),
      onHeartbeat: () => {
        heartbeats += 1;
      },
    });

    expect(rem).toBe("");
    expect(heartbeats).toBe(1);
    expect(frames).toHaveLength(2);
    expect(frames[0].id).toBe("evt-1");
    expect(frames[1].event).toBe("escalation.created");
  });

  it("preserves incomplete trailing data across split chunks", () => {
    const frames: Array<{ id?: string; event?: string; data: string }> = [];
    const rem1 = parseSseBuffer('id: evt-3\nevent: call.ended\ndata: {"event_id":', {
      onFrame: (f) => frames.push(f),
    });
    expect(frames).toHaveLength(0);

    const rem2 = parseSseBuffer(
      `${rem1}"evt-3","event_type":"call.ended","hospital_id":"h1","occurred_at":"t","payload":{}}\n\n`,
      { onFrame: (f) => frames.push(f) },
    );
    expect(rem2).toBe("");
    expect(frames).toHaveLength(1);
    expect(frames[0].id).toBe("evt-3");
  });
});

describe("connectRealtimeSse", () => {
  it("sends auth & tenant headers, handles missing IDs & malformed JSON, and reconnects with Last-Event-ID", async () => {
    const received: ContractRealtimeEvent[] = [];
    const states: ConnectionState[] = [];
    const seenHeaders: Array<Record<string, string>> = [];
    let callCount = 0;

    const mockFetch: typeof fetch = async (_url, init) => {
      seenHeaders.push((init?.headers ?? {}) as Record<string, string>);
      callCount += 1;

      if (callCount === 1) {
        return new Response(
          makeChunkStream([
            'id: evt-10\nevent: call.started\ndata: {"event_id":"evt-10","event_type":"call.started","hospital_id":"hosp-1","occurred_at":"t1","payload":{"call_id":"c1"}}\n\n',
            "event: call.ended\ndata: {bad json\n\n",
            'event: journey.transitioned\ndata: {"event_id":"","event_type":"journey.transitioned","hospital_id":"hosp-1","occurred_at":"t2","payload":{"call_id":"c1","to_state":"VERIFIED"}}\n\n',
            'event: patient.verified\ndata: {"event_id":"evt-12","event_type":"patient.verified","hospital_id":"hosp-1","occurred_at":"t2","payload":{"call_id":"c1","journey_state":"VERIFIED"}}\n\n',
          ]),
          { status: 200 },
        );
      }

      if (callCount === 2) {
        return new Response(
          makeChunkStream([
            'id: evt-11\nevent: escalation.resolved\ndata: {"event_id":"evt-11","event_type":"escalation.resolved","hospital_id":"hosp-1","occurred_at":"t3","payload":{"escalation_id":"e1"}}\n\n',
            'id: evt-13\nevent: escalation.transfer_updated\ndata: {"event_id":"evt-13","event_type":"escalation.transfer_updated","hospital_id":"hosp-1","occurred_at":"t4","payload":{"escalation_id":"e1","transfer_state":"TRANSFER_COMPLETED"}}\n\n',
          ]),
          { status: 200 },
        );
      }

      return await new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => {
          reject(new DOMException("Aborted", "AbortError"));
        });
      });
    };

    const disconnect = connectRealtimeSse({
      baseUrl: "http://localhost:8000/api/v1",
      token: "test-jwt-token",
      hospitalId: "hosp-1",
      branchId: "branch-1",
      fetchImpl: mockFetch,
      baseRetryDelayMs: 5,
      maxRetryDelayMs: 10,
      maxRetries: 2,
      onEvent: (evt) => received.push(evt),
      onStateChange: (s) => states.push(s),
    });

    await new Promise((r) => setTimeout(r, 60));
    disconnect();

    expect(seenHeaders[0]["Authorization"]).toBe("Bearer test-jwt-token");
    expect(seenHeaders[0]["X-Hospital-ID"]).toBe("hosp-1");
    expect(seenHeaders[0]["X-Branch-ID"]).toBe("branch-1");
    expect(seenHeaders[1]["Last-Event-ID"]).toBe("evt-12");
    expect(received.map((e) => e.event_type)).toEqual([
      "call.started",
      "journey.transitioned",
      "patient.verified",
      "escalation.resolved",
      "escalation.transfer_updated",
    ]);
    expect(states).toContain("connected");
    expect(states).toContain("disconnected");
  });

  it("stops retrying on 401/403 authentication failure", async () => {
    const states: ConnectionState[] = [];
    let attempts = 0;

    const mockFetch: typeof fetch = async () => {
      attempts += 1;
      return new Response(null, { status: 401 });
    };

    const disconnect = connectRealtimeSse({
      baseUrl: "http://localhost:8000/api/v1",
      token: "expired-jwt",
      hospitalId: "hosp-1",
      fetchImpl: mockFetch,
      baseRetryDelayMs: 5,
      onEvent: () => {},
      onStateChange: (s) => states.push(s),
    });

    await new Promise((r) => setTimeout(r, 30));
    disconnect();

    expect(attempts).toBe(1);
    expect(states).toContain("auth_failed");
  });

  it("supports manual stream cancellation via returned cleanup function", async () => {
    const states: ConnectionState[] = [];
    const mockFetch: typeof fetch = async (_url, init) => {
      return await new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => {
          reject(new DOMException("Aborted", "AbortError"));
        });
      });
    };

    const disconnect = connectRealtimeSse({
      baseUrl: "http://localhost:8000/api/v1",
      token: "jwt",
      hospitalId: "hosp-1",
      fetchImpl: mockFetch,
      onEvent: () => {},
      onStateChange: (s) => states.push(s),
    });

    disconnect();
    await new Promise((r) => setTimeout(r, 20));
    expect(states).toContain("disconnected");
  });
});

