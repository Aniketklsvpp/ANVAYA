import createClient from "openapi-fetch";
import type { RealtimeEventClient, SupervisorApiClient } from "./client";
import type { components, paths } from "./generated/schema";
import { connectRealtimeSse } from "./sseClient";
import type {
  AuditLogEntry,
  CallSessionRecord,
  ConnectionState,
  DashboardEvent,
  EscalationAlert,
  JourneyStage,
  LanguageCode,
  SupervisorSnapshot,
} from "../types/supervisor";

export interface LiveAdapterConfig {
  baseUrl: string;
  token: string;
  hospitalId: string;
  branchId?: string;
  fetchImpl?: typeof fetch;
}

export class BackendApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "BackendApiError";
    this.status = status;
    this.code = code;
  }
}

function mapCanonicalStateToStage(
  state: components["schemas"]["JourneyState"],
): JourneyStage {
  switch (state) {
    case "CALL_STARTED":
    case "INTENT_IDENTIFIED":
    case "IDENTIFICATION_REQUIRED":
      return "identification";
    case "VERIFICATION_PENDING":
    case "VERIFIED":
      return "verification";
    case "REGISTRATION_IN_PROGRESS":
      return "registration";
    case "INTAKE_COMPLETED":
      return "pre_visit_intake";
    case "APPOINTMENT_SELECTION":
    case "APPOINTMENT_CONFIRMED":
      return "appointment";
    case "PREPARATION_PENDING":
    case "PREPARATION_COMPLETED":
      return "preparation";
    case "IN_HOSPITAL_COORDINATION":
      return "in_hospital_coordination";
    case "FOLLOW_UP":
    case "COMPLETED":
      return "follow_up";
    case "ESCALATION":
      return "escalation";
  }
}

function mapLanguage(raw?: string): LanguageCode {
  if (raw === "hi") return "hi";
  if (raw === "hinglish") return "hinglish";
  return "en";
}

function extractApiError(status: number, errorBody: unknown): BackendApiError {
  if (errorBody && typeof errorBody === "object" && "error" in errorBody) {
    const err = (errorBody as { error?: { code?: string; message?: string } }).error;
    if (err) {
      return new BackendApiError(
        status,
        err.code ?? `HTTP_${status}`,
        err.message ?? `Backend request failed (${status})`,
      );
    }
  }
  return new BackendApiError(
    status,
    `HTTP_${status}`,
    `Backend request failed with HTTP ${status}`,
  );
}

/**
 * Live REST + SSE supervisor adapter backed by generated OpenAPI types & openapi-fetch.
 * Never silently falls back to mock data when live calls fail.
 */
export class LiveSupervisorAdapter implements SupervisorApiClient, RealtimeEventClient {
  readonly isDemoAdapter = false;
  private readonly config: LiveAdapterConfig;
  private readonly client: ReturnType<typeof createClient<paths>>;

  constructor(config: LiveAdapterConfig) {
    if (!config.baseUrl || !config.token || !config.hospitalId) {
      throw new BackendApiError(
        400,
        "CONFIGURATION_ERROR",
        "Live mode requires API base URL, bearer token, and hospital ID.",
      );
    }
    this.config = config;
    this.client = createClient<paths>({
      baseUrl: config.baseUrl.replace(/\/+$/, ""),
      fetch: config.fetchImpl,
      headers: {
        Authorization: `Bearer ${config.token}`,
        "X-Hospital-ID": config.hospitalId,
        ...(config.branchId ? { "X-Branch-ID": config.branchId } : {}),
      },
    });
  }

  async fetchSnapshot(): Promise<SupervisorSnapshot> {
    const [overviewRes, callsRes, escRes, auditRes] = await Promise.all([
      this.client.GET("/dashboard/overview", {
        params: {
          header: { "X-Hospital-ID": this.config.hospitalId },
        },
      }),
      this.client.GET("/dashboard/calls", {
        params: { header: { "X-Hospital-ID": this.config.hospitalId } },
      }),
      this.client.GET("/dashboard/escalations", {
        params: { header: { "X-Hospital-ID": this.config.hospitalId } },
      }),
      this.client.GET("/dashboard/audit-logs", {
        params: { header: { "X-Hospital-ID": this.config.hospitalId } },
      }),
    ]);

    if (overviewRes.error) {
      throw extractApiError(overviewRes.response.status, overviewRes.error);
    }
    if (callsRes.error) {
      throw extractApiError(callsRes.response.status, callsRes.error);
    }
    if (escRes.error) {
      throw extractApiError(escRes.response.status, escRes.error);
    }
    if (auditRes.error) {
      throw extractApiError(auditRes.response.status, auditRes.error);
    }

    const calls: CallSessionRecord[] = (callsRes.data?.items ?? []).map((c) => ({
      callRef: c.call_id,
      hospitalName: this.config.hospitalId,
      branchName: c.branch_id ?? "Primary",
      startTime: c.started_at,
      durationSeconds: 0,
      language: mapLanguage(c.language),
      conversationStatus: c.status,
      currentJourneyStage: mapCanonicalStateToStage(c.journey_state),
      currentOperation: c.journey_state,
      callStatus:
        c.journey_state === "ESCALATION"
          ? "escalated"
          : c.status === "ACTIVE"
            ? "active"
            : "completed",
      patientVerified: c.is_patient_verified,
      verifiedPatientRef: undefined,
      responseLatencyMs: null,
      extractedInfo: {
        journey_id: c.journey_id,
        journey_state: c.journey_state,
      },
      journeyHistory: [],
      transcript: [],
      toolCalls: [],
      bookingCompleted: c.journey_state === "APPOINTMENT_CONFIRMED",
    }));

    const escalations: EscalationAlert[] = (escRes.data?.items ?? []).map((e) => ({
      id: e.escalation_id,
      callRef: e.call_id,
      reason: e.reason_code,
      urgencyClassification: e.severity,
      callSummary: e.summary,
      verifiedPatientInfo: e.is_patient_verified ? e.patient_id ?? "Verified" : null,
      completedActions: [],
      handoffStatus:
        e.status === "OPEN"
          ? "queued"
          : e.status === "CLAIMED"
            ? "acknowledged"
            : "transferred",
      assignedStaff: e.assigned_staff_id ?? null,
      createdAt: e.created_at,
    }));

    const auditLogs: AuditLogEntry[] = (auditRes.data?.items ?? []).map((a) => ({
      id: a.audit_id,
      timestamp: a.occurred_at,
      callRef: a.call_id ?? "N/A",
      category: "tool_action",
      actor: a.actor_type === "SUPERVISOR" ? "supervisor" : "backend_tool",
      outcome: "success",
      summary: `${a.action} (${a.resource_type})`,
    }));

    return {
      isDemoData: false,
      calls,
      escalations,
      auditLogs,
      overview: overviewRes.data
        ? {
            activeCallsCount: overviewRes.data.active_calls_count,
            openEscalationsCount: overviewRes.data.open_escalations_count,
            criticalEscalationsCount: overviewRes.data.critical_escalations_count,
            appointmentsBookedToday: overviewRes.data.appointments_booked_today,
          }
        : undefined,
    };
  }

  private async transitionEscalation(
    escalationId: string,
    action: "CLAIM" | "RESOLVE",
    staffName: string,
    resolutionNotes?: string,
  ): Promise<void> {
    const res = await this.client.POST("/escalations/{escalation_id}/resolve", {
      params: {
        path: { escalation_id: escalationId },
        header: { "X-Hospital-ID": this.config.hospitalId },
      },
      body: {
        action,
        staff_id: staffName,
        ...(resolutionNotes ? { resolution_notes: resolutionNotes } : {}),
      },
    });
    if (res.error) {
      throw extractApiError(res.response.status, res.error);
    }
  }

  async acknowledgeEscalation(escalationId: string, staffName: string): Promise<void> {
    await this.transitionEscalation(escalationId, "CLAIM", staffName);
  }

  async resolveEscalation(
    escalationId: string,
    staffName: string,
    resolutionNotes?: string,
  ): Promise<void> {
    await this.transitionEscalation(escalationId, "RESOLVE", staffName, resolutionNotes);
  }

  connect(
    onEvent: (event: DashboardEvent) => void,
    onStateChange: (state: ConnectionState) => void,
  ): () => void {
    return connectRealtimeSse({
      baseUrl: this.config.baseUrl,
      token: this.config.token,
      hospitalId: this.config.hospitalId,
      branchId: this.config.branchId,
      fetchImpl: this.config.fetchImpl,
      onEvent: (evt) => onEvent({ type: "contract_event", event: evt }),
      onStateChange: (state) => onStateChange(state),
    });
  }
}

