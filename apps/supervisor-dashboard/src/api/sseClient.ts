import type {
  ConnectionState,
  ContractRealtimeEvent,
  ContractRealtimeEventType,
} from "../types/supervisor";

export interface SseStreamOptions {
  baseUrl: string;
  token: string;
  hospitalId: string;
  branchId?: string;
  lastEventId?: string;
  fetchImpl?: typeof fetch;
  baseRetryDelayMs?: number;
  maxRetryDelayMs?: number;
  maxRetries?: number;
  onEvent: (event: ContractRealtimeEvent) => void;
  onStateChange: (state: ConnectionState, errorMessage?: string) => void;
  onHeartbeat?: () => void;
}

const VALID_CONTRACT_EVENTS = new Set<ContractRealtimeEventType>([
  "call.started",
  "call.ended",
  "patient.verified",
  "journey.transitioned",
  "safety.flagged",
  "escalation.created",
  "escalation.resolved",
  "escalation.transfer_updated",
  "appointment.booked",
  "appointment.rescheduled",
  "appointment.cancelled",
  "queue.updated",
]);

/**
 * Pure SSE frame parser handling partial chunks, CRLF/LF, heartbeats,
 * missing IDs, and malformed JSON.
 */
export function parseSseBuffer(
  buffer: string,
  callbacks: {
    onFrame: (frame: { id?: string; event?: string; data: string }) => void;
    onHeartbeat?: () => void;
  },
): string {
  const normalized = buffer.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  const blocks = normalized.split("\n\n");
  const remainder = blocks.pop() ?? "";

  for (const block of blocks) {
    if (!block.trim()) continue;
    const lines = block.split("\n");
    let id: string | undefined;
    let eventName: string | undefined;
    const dataLines: string[] = [];
    let sawComment = false;

    for (const line of lines) {
      if (line.startsWith(":")) {
        sawComment = true;
        continue;
      }
      const colonIdx = line.indexOf(":");
      const field = colonIdx === -1 ? line : line.slice(0, colonIdx);
      let value = colonIdx === -1 ? "" : line.slice(colonIdx + 1);
      if (value.startsWith(" ")) value = value.slice(1);

      if (field === "id") {
        id = value;
      } else if (field === "event") {
        eventName = value;
      } else if (field === "data") {
        dataLines.push(value);
      }
    }

    if (sawComment && dataLines.length === 0) {
      callbacks.onHeartbeat?.();
      continue;
    }

    if (dataLines.length > 0) {
      callbacks.onFrame({
        id,
        event: eventName,
        data: dataLines.join("\n"),
      });
    }
  }

  return remainder;
}

/**
 * Connect to GET /api/v1/events/stream via fetch() so Authorization and
 * X-Hospital-ID / X-Branch-ID / Last-Event-ID headers are sent securely.
 * Never places JWTs in URLs or logs.
 */
export function connectRealtimeSse(options: SseStreamOptions): () => void {
  const controller = new AbortController();
  const fetchFn = options.fetchImpl ?? fetch;
  const baseDelay = options.baseRetryDelayMs ?? 500;
  const maxDelay = options.maxRetryDelayMs ?? 15000;
  const maxRetries = options.maxRetries ?? 10;

  let lastEventId = options.lastEventId;
  let attempt = 0;
  let closed = false;

  const streamUrl = `${options.baseUrl.replace(/\/+$/, "")}/events/stream`;

  async function pump(): Promise<void> {
    while (!closed && !controller.signal.aborted) {
      options.onStateChange(attempt === 0 ? "connecting" : "reconnecting");
      const headers: Record<string, string> = {
        Accept: "text/event-stream",
        Authorization: `Bearer ${options.token}`,
        "X-Hospital-ID": options.hospitalId,
      };
      if (options.branchId) {
        headers["X-Branch-ID"] = options.branchId;
      }
      if (lastEventId) {
        headers["Last-Event-ID"] = lastEventId;
      }

      try {
        const resp = await fetchFn(streamUrl, {
          method: "GET",
          headers,
          signal: controller.signal,
        });

        if (resp.status === 401 || resp.status === 403) {
          options.onStateChange(
            "auth_failed",
            `Authentication failed (HTTP ${resp.status}). Please re-authenticate.`,
          );
          return;
        }

        if (!resp.ok || !resp.body) {
          throw new Error(`SSE stream HTTP ${resp.status}`);
        }

        attempt = 0;
        options.onStateChange("connected");

        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (!closed && !controller.signal.aborted) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          buffer = parseSseBuffer(buffer, {
            onHeartbeat: options.onHeartbeat,
            onFrame: (frame) => {
              let parsed: unknown;
              try {
                parsed = JSON.parse(frame.data);
              } catch {
                return;
              }
              if (!parsed || typeof parsed !== "object") return;
              const obj = parsed as Record<string, unknown>;
              const rawType = (frame.event ?? obj.event_type) as ContractRealtimeEventType;
              if (!VALID_CONTRACT_EVENTS.has(rawType)) return;

              const resolvedId =
                frame.id ||
                (typeof obj.event_id === "string" ? obj.event_id : "");
              if (resolvedId) {
                lastEventId = resolvedId;
              }

              options.onEvent({
                event_id: resolvedId,
                event_type: rawType,
                hospital_id:
                  typeof obj.hospital_id === "string"
                    ? obj.hospital_id
                    : options.hospitalId,
                branch_id:
                  typeof obj.branch_id === "string" ? obj.branch_id : null,
                occurred_at:
                  typeof obj.occurred_at === "string"
                    ? obj.occurred_at
                    : new Date().toISOString(),
                payload:
                  obj.payload && typeof obj.payload === "object"
                    ? (obj.payload as Record<string, unknown>)
                    : {},
              });
            },
          });
        }

        if (closed || controller.signal.aborted) {
          options.onStateChange("disconnected");
          return;
        }
        attempt += 1;
        if (attempt > maxRetries) {
          options.onStateChange("error", "SSE stream closed by server");
          return;
        }
        const reconnectDelay = Math.min(maxDelay, baseDelay * 2 ** (attempt - 1));
        options.onStateChange("reconnecting");
        await new Promise((resolve) => setTimeout(resolve, reconnectDelay));
      } catch (err: unknown) {
        if (closed || controller.signal.aborted) {
          options.onStateChange("disconnected");
          return;
        }
        attempt += 1;
        if (attempt > maxRetries) {
          options.onStateChange(
            "error",
            err instanceof Error ? err.message : "SSE stream disconnected",
          );
          return;
        }
        const delay = Math.min(maxDelay, baseDelay * 2 ** (attempt - 1));
        options.onStateChange("reconnecting");
        await new Promise((resolve) => setTimeout(resolve, delay));
      }
    }
  }

  void pump();

  return () => {
    closed = true;
    controller.abort();
    options.onStateChange("disconnected");
  };
}

