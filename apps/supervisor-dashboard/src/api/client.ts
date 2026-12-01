import type { ConnectionState, DashboardEvent, SupervisorSnapshot } from "../types/supervisor";

/**
 * Abstract API interface for the ANVAYA Supervisor Dashboard.
 * Person 1's OpenAPI-backed HTTP client will implement this interface once
 * contracts/openapi.yaml is published.
 */
export interface SupervisorApiClient {
  readonly isDemoAdapter: boolean;
  fetchSnapshot(): Promise<SupervisorSnapshot>;
  acknowledgeEscalation(escalationId: string, staffName: string): Promise<void>;
  resolveEscalation(
    escalationId: string,
    staffName: string,
    resolutionNotes?: string,
  ): Promise<void>;
}

/**
 * Abstract real-time event stream client (WebSocket / SSE).
 * Handles connection state, reconnection, and clean teardown.
 */
export interface RealtimeEventClient {
  readonly isDemoAdapter: boolean;
  connect(
    onEvent: (event: DashboardEvent) => void,
    onStateChange: (state: ConnectionState) => void,
  ): () => void;
}

