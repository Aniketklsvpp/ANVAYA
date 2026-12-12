import createClient from "openapi-fetch";
import type { RealtimeEventClient, SupervisorApiClient } from "./client";
import type { components, paths } from "./generated/schema";
import { connectRealtimeSse } from "./sseClient";
import type {
  AuditLogEntry,
  CallStatus,
  CallSessionRecord,
  ConnectionState,
  DashboardEvent,
  EscalationAlert,
  IntegrationsSnapshot,
  JourneyStage,
  KnowledgeCategory,
  KnowledgeDocumentItem,
  KnowledgeQueryTestResult,
  KnowledgeSubsystemStatus,
  LanguageCode,
  NotificationHistoryItem,
  OperationalAvailabilityData,
  SupervisorSnapshot,
  TransferActionResult,
  ContractRealtimeEvent,
} from "../types/supervisor";

function mapKnowledgeDocument(
  doc: components["schemas"]["KnowledgeDocumentRecord"],
): KnowledgeDocumentItem {
  return {
    documentId: doc.document_id,
    hospitalId: doc.hospital_id,
    branchId: doc.branch_id ?? null,
    title: doc.title,
    category: doc.category,
    language: doc.language,
    status: doc.status,
    isApproved: doc.is_approved,
    version: doc.version,
    sourceFormat: doc.source_format,
    sourceFilename: doc.source_filename ?? null,
    chunkCount: doc.chunk_count,
    embeddedChunkCount: doc.embedded_chunk_count,
    submittedBy: doc.submitted_by ?? null,
    approvedBy: doc.approved_by ?? null,
    rejectionReason: doc.rejection_reason ?? null,
    ingestionError: doc.ingestion_error ?? null,
    promptInjectionWarnings: doc.prompt_injection_warnings ?? [],
    ingestedAt: doc.ingested_at,
    lastVerifiedAt: doc.last_verified_at,
  };
}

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

const JOURNEY_STATES: readonly components["schemas"]["JourneyState"][] = [
  "CALL_STARTED",
  "INTENT_IDENTIFIED",
  "IDENTIFICATION_REQUIRED",
  "VERIFICATION_PENDING",
  "VERIFIED",
  "REGISTRATION_IN_PROGRESS",
  "INTAKE_COMPLETED",
  "APPOINTMENT_SELECTION",
  "APPOINTMENT_CONFIRMED",
  "PREPARATION_PENDING",
  "PREPARATION_COMPLETED",
  "IN_HOSPITAL_COORDINATION",
  "FOLLOW_UP",
  "COMPLETED",
  "ESCALATION",
];

const VERIFIED_JOURNEY_STATES: ReadonlySet<string> = new Set([
  "VERIFIED",
  "INTAKE_COMPLETED",
  "APPOINTMENT_SELECTION",
  "APPOINTMENT_CONFIRMED",
  "PREPARATION_PENDING",
  "PREPARATION_COMPLETED",
  "IN_HOSPITAL_COORDINATION",
  "FOLLOW_UP",
  "COMPLETED",
]);

function isJourneyState(
  value: unknown,
): value is components["schemas"]["JourneyState"] {
  return typeof value === "string" && JOURNEY_STATES.some((state) => state === value);
}

function mapCallStatus(callStatus: unknown, journeyState: unknown): CallStatus {
  if (callStatus === "TRANSFERRED") return "transferred";
  if (callStatus === "DROPPED") return "disconnected";
  if (callStatus === "ACTIVE") {
    return journeyState === "ESCALATION" ? "escalated" : "active";
  }
  return "completed";
}

export function applyCallContractEvent(
  call: CallSessionRecord,
  event: ContractRealtimeEvent,
): CallSessionRecord {
  if (event.payload.call_id !== call.callRef) return call;

  if (event.event_type === "call.ended") {
    const callStatus = mapCallStatus(event.payload.status, null);
    return {
      ...call,
      callStatus,
      conversationStatus: callStatus === "transferred" ? "TRANSFERRED" : "ENDED",
    };
  }

  if (event.event_type === "patient.verified") {
    const journeyState = event.payload.journey_state;
    return {
      ...call,
      patientVerified: true,
      ...(isJourneyState(journeyState)
        ? {
            currentJourneyStage: mapCanonicalStateToStage(journeyState),
            currentOperation: journeyState,
          }
        : {}),
    };
  }

  if (event.event_type === "journey.transitioned") {
    const journeyState = event.payload.to_state;
    if (typeof journeyState !== "string") return call;
    return {
      ...call,
      currentOperation: journeyState,
      ...(isJourneyState(journeyState)
        ? { currentJourneyStage: mapCanonicalStateToStage(journeyState) }
        : {}),
      patientVerified:
        call.patientVerified || VERIFIED_JOURNEY_STATES.has(journeyState),
    };
  }

  if (
    event.event_type === "appointment.booked" ||
    event.event_type === "appointment.rescheduled" ||
    event.event_type === "appointment.cancelled"
  ) {
    return {
      ...call,
      currentJourneyStage: "appointment",
      currentOperation: event.event_type,
      bookingCompleted: event.event_type !== "appointment.cancelled",
    };
  }

  return call;
}

const LANGUAGE_MAP: Record<string, LanguageCode> = {
  en: "en",
  hi: "hi",
  hinglish: "hinglish",
  kn: "kn",
  kanglish: "kanglish",
};

function mapLanguage(raw?: string): LanguageCode {
  if (!raw) return "en";
  return LANGUAGE_MAP[raw.trim().toLowerCase()] ?? "en";
}

function computeDurationSeconds(
  startedAt?: string,
  endedAt?: string | null,
  callStatus?: string,
): number {
  const startMs = startedAt ? Date.parse(startedAt) : Number.NaN;
  if (Number.isNaN(startMs)) return 0;
  const endMs = endedAt
    ? Date.parse(endedAt)
    : callStatus === "ACTIVE"
      ? Date.now()
      : Number.NaN;
  if (Number.isNaN(endMs)) return 0;
  return Math.max(0, Math.round((endMs - startMs) / 1000));
}

function mapAuditToToolCall(
  audit: components["schemas"]["AuditLogEntry"],
): CallSessionRecord["toolCalls"][number] {
  return {
    id: audit.audit_id,
    toolName: audit.action,
    status: "succeeded",
    latencyMs: null,
    timestamp: audit.occurred_at,
    summary: `${audit.resource_type} (${audit.actor_type.toLowerCase()})`,
  };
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

    const rawAudits = auditRes.data?.items ?? [];
    const toolCallsByCallId = new Map<string, CallSessionRecord["toolCalls"]>();
    for (const entry of rawAudits) {
      if (!entry.call_id) continue;
      const list = toolCallsByCallId.get(entry.call_id) ?? [];
      list.push(mapAuditToToolCall(entry));
      toolCallsByCallId.set(entry.call_id, list);
    }

    const calls: CallSessionRecord[] = (callsRes.data?.items ?? []).map((c) => ({
      callRef: c.call_id,
      hospitalName: this.config.hospitalId,
      branchName: c.branch_id ?? "Primary",
      startTime: c.started_at,
      durationSeconds: computeDurationSeconds(c.started_at, c.ended_at, c.status),
      language: mapLanguage(c.language),
      conversationStatus: c.status,
      currentJourneyStage: mapCanonicalStateToStage(c.journey_state),
      currentOperation: c.journey_state,
      callStatus: mapCallStatus(c.status, c.journey_state),
      patientVerified: c.is_patient_verified,
      verifiedPatientRef: undefined,
      responseLatencyMs: null,
      extractedInfo: {
        journey_id: c.journey_id,
        journey_state: c.journey_state,
        ...(c.intent ? { intent: c.intent } : {}),
      },
      journeyHistory: [],
      transcript: [],
      toolCalls: toolCallsByCallId.get(c.call_id) ?? [],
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
      status: e.status,
      assignedStaff: e.assigned_staff_id ?? null,
      createdAt: e.created_at,
      transferState: e.transfer_state,
      transferDestinationType: e.transfer_destination_type ?? null,
      transferTarget: e.transfer_target ?? null,
      transferFailureReason: e.transfer_failure_reason ?? null,
    }));

    const auditLogs: AuditLogEntry[] = rawAudits.map((a) => ({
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

  async fetchCallDetails(
    callId: string,
    journeyId?: string,
  ): Promise<
    Partial<Pick<CallSessionRecord, "journeyHistory" | "toolCalls" | "extractedInfo" | "language">>
  > {
    const callPromise = this.client.GET("/calls/{call_id}", {
      params: {
        path: { call_id: callId },
        header: { "X-Hospital-ID": this.config.hospitalId },
      },
    });
    const historyPromise = journeyId
      ? this.client.GET("/journeys/{journey_id}/history", {
          params: {
            path: { journey_id: journeyId },
            header: { "X-Hospital-ID": this.config.hospitalId },
          },
        })
      : Promise.resolve(null);
    const auditPromise = this.client.GET("/dashboard/audit-logs", {
      params: {
        header: { "X-Hospital-ID": this.config.hospitalId },
        query: { call_id: callId, limit: 50 },
      },
    });

    const [callRes, historyRes, auditRes] = await Promise.allSettled([
      callPromise,
      historyPromise,
      auditPromise,
    ]);
    const out: Partial<
      Pick<CallSessionRecord, "journeyHistory" | "toolCalls" | "extractedInfo" | "language">
    > = {};

    if (callRes.status === "fulfilled" && callRes.value.data) {
      out.language = mapLanguage(callRes.value.data.language);
    }

    if (historyRes.status === "fulfilled" && historyRes.value && historyRes.value.data) {
      const hData = historyRes.value.data;
      out.journeyHistory = hData.transitions.map((ev) => ({
        stage: mapCanonicalStateToStage(ev.to_state),
        timestamp: ev.occurred_at,
        note: ev.reason || `${ev.from_state ?? "START"} → ${ev.to_state}`,
      }));
      out.extractedInfo = {
        journey_id: hData.journey_id,
      };
    }

    if (auditRes.status === "fulfilled" && auditRes.value.data) {
      out.toolCalls = auditRes.value.data.items.map(mapAuditToToolCall);
    }

    return out;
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

  async fetchOperationalAvailability(params: {
    dateFrom: string;
    dateTo: string;
    departmentId?: string;
  }): Promise<OperationalAvailabilityData> {
    const [deptRes, docRes] = await Promise.all([
      this.client.GET("/departments", {
        params: {
          header: {
            "X-Hospital-ID": this.config.hospitalId,
            ...(this.config.branchId ? { "X-Branch-ID": this.config.branchId } : {}),
          },
        },
      }),
      this.client.GET("/doctors", {
        params: {
          header: {
            "X-Hospital-ID": this.config.hospitalId,
            ...(this.config.branchId ? { "X-Branch-ID": this.config.branchId } : {}),
          },
          query: params.departmentId ? { department_id: params.departmentId } : undefined,
        },
      }),
    ]);

    if (deptRes.error) {
      throw extractApiError(deptRes.response.status, deptRes.error);
    }
    if (docRes.error) {
      throw extractApiError(docRes.response.status, docRes.error);
    }

    const departments = (deptRes.data?.departments ?? []).map((d) => ({
      id: d.department_id,
      name: d.name,
      code: d.code,
    }));
    const deptNameById = new Map(departments.map((d) => [d.id, d.name]));

    const doctors = (docRes.data?.doctors ?? []).map((doc) => ({
      id: doc.doctor_id,
      fullName: doc.full_name,
      departmentName: doc.department_name ?? deptNameById.get(doc.department_id) ?? "General",
      specialization: doc.specialty ?? "Specialist",
      languages: doc.languages ?? [],
      acceptingNewPatients: doc.accepting_new_patients,
    }));

    if (!this.config.branchId) {
      return {
        departments,
        doctors,
        slots: [],
        branchScoped: false,
      };
    }

    const availRes = await this.client.GET("/appointments/availability", {
      params: {
        header: {
          "X-Hospital-ID": this.config.hospitalId,
          "X-Branch-ID": this.config.branchId,
        },
        query: {
          date_from: params.dateFrom,
          date_to: params.dateTo,
          ...(params.departmentId ? { department_id: params.departmentId } : {}),
        },
      },
    });
    if (availRes.error) {
      throw extractApiError(availRes.response.status, availRes.error);
    }

    const slots = (availRes.data?.slots ?? []).map((slot) => ({
      slotId: slot.slot_id,
      doctorId: slot.doctor_id,
      doctorName: slot.doctor_name,
      departmentName: deptNameById.get(slot.department_id) ?? "Specialty",
      localDate: slot.local_date ?? params.dateFrom,
      localStartTime: slot.local_start_time ?? slot.start_time.slice(11, 16),
      consultationType: slot.consultation_type,
      available: slot.available,
    }));

    return {
      departments,
      doctors,
      slots,
      branchScoped: true,
    };
  }

  async fetchKnowledgeStatus(): Promise<KnowledgeSubsystemStatus> {
    const res = await this.client.GET("/knowledge/status", {
      params: { header: { "X-Hospital-ID": this.config.hospitalId } },
    });
    if (res.error) throw extractApiError(res.response.status, res.error);
    const d = res.data;
    return {
      pgvectorAvailable: d.pgvector_available,
      pgvectorInstalled: d.pgvector_installed,
      pgvectorActivationHint: d.pgvector_activation_hint,
      embeddingProvider: d.embedding_provider,
      embeddingModel: d.embedding_model,
      embeddingDimensions: d.embedding_dimensions,
      embeddingsReady: d.embeddings_ready,
      keywordFallbackActive: d.keyword_fallback_active,
      totalDocuments: d.total_documents,
      approvedDocuments: d.approved_documents,
      pendingDocuments: d.pending_documents,
      totalChunks: d.total_chunks,
      embeddedChunksMatchingModel: d.embedded_chunks_matching_model,
    };
  }

  async fetchKnowledgeDocuments(): Promise<KnowledgeDocumentItem[]> {
    const res = await this.client.GET("/knowledge/documents", {
      params: {
        header: {
          "X-Hospital-ID": this.config.hospitalId,
          ...(this.config.branchId ? { "X-Branch-ID": this.config.branchId } : {}),
        },
      },
    });
    if (res.error) throw extractApiError(res.response.status, res.error);
    return (res.data?.documents ?? []).map(mapKnowledgeDocument);
  }

  async ingestKnowledgeDocument(payload: {
    title: string;
    category: KnowledgeCategory;
    language: string;
    content: string;
    sourceFormat: "txt" | "md" | "text";
    sourceFilename?: string | null;
    submitForApproval?: boolean;
  }): Promise<KnowledgeDocumentItem> {
    const res = await this.client.POST("/knowledge/documents", {
      params: {
        header: {
          "X-Hospital-ID": this.config.hospitalId,
          ...(this.config.branchId ? { "X-Branch-ID": this.config.branchId } : {}),
        },
      },
      body: {
        title: payload.title,
        category: payload.category,
        language: payload.language,
        content: payload.content,
        source_format: payload.sourceFormat,
        source_filename: payload.sourceFilename ?? null,
        branch_id: this.config.branchId ?? null,
        submit_for_approval: payload.submitForApproval ?? true,
      },
    });
    if (res.error) throw extractApiError(res.response.status, res.error);
    return mapKnowledgeDocument(res.data);
  }

  async reviewKnowledgeDocument(
    documentId: string,
    action: "APPROVE" | "REJECT" | "ARCHIVE",
    rejectionReason?: string,
  ): Promise<KnowledgeDocumentItem> {
    const res = await this.client.POST("/knowledge/documents/{document_id}/review", {
      params: {
        header: { "X-Hospital-ID": this.config.hospitalId },
        path: { document_id: documentId },
      },
      body: { action, rejection_reason: rejectionReason ?? null },
    });
    if (res.error) throw extractApiError(res.response.status, res.error);
    return mapKnowledgeDocument(res.data);
  }

  async testKnowledgeQuery(params: {
    query: string;
    category?: KnowledgeCategory;
    language?: string;
  }): Promise<KnowledgeQueryTestResult> {
    const res = await this.client.POST("/knowledge/query", {
      params: {
        header: {
          "X-Hospital-ID": this.config.hospitalId,
          ...(this.config.branchId ? { "X-Branch-ID": this.config.branchId } : {}),
        },
      },
      body: {
        query: params.query,
        category: params.category,
        language: params.language ?? "en",
        top_k: 3,
      },
    });
    if (res.error) throw extractApiError(res.response.status, res.error);
    const data = res.data;
    return {
      found: data.found,
      answerPolicy: data.answer_policy,
      retrievalMode: data.retrieval_mode ?? null,
      fallbackMessage: data.fallback_message ?? null,
      snippets: (data.snippets ?? []).map((s) => ({
        documentId: s.document_id,
        title: s.title,
        category: s.category,
        content: s.content,
        confidence: s.confidence,
        lastVerifiedAt: s.last_verified_at,
        sectionHeading: s.section_heading ?? null,
        pageNumber: s.page_number ?? null,
        retrievalMode: s.retrieval_mode ?? null,
      })),
    };
  }

  async requestEscalationTransfer(
    escalationId: string,
    destinationType: string,
    notes?: string,
  ): Promise<TransferActionResult> {
    const res = await this.client.POST("/telephony/escalations/{escalation_id}/transfer", {
      params: {
        header: { "X-Hospital-ID": this.config.hospitalId },
        path: { escalation_id: escalationId },
      },
      body: {
        destination_type: destinationType,
        notes: notes ?? null,
      },
    });
    if (res.error) throw extractApiError(res.response.status, res.error);
    return {
      escalationId: res.data.escalation_id,
      transferState: res.data.transfer_state,
      destinationMasked: res.data.destination_masked ?? null,
      failureReason: res.data.failure_reason ?? null,
      fallbackInstructions: res.data.fallback_instructions,
    };
  }

  async fetchIntegrationsSnapshot(): Promise<IntegrationsSnapshot> {
    const headers = { "X-Hospital-ID": this.config.hospitalId };
    const [telRes, hisRes, notifReadyRes, notifListRes] = await Promise.all([
      this.client.GET("/telephony/readiness", { params: { header: headers } }),
      this.client.GET("/his/readiness", { params: { header: headers } }),
      this.client.GET("/notifications/readiness"),
      this.client.GET("/notifications", { params: { header: headers, query: { limit: 30 } } }),
    ]);
    if (telRes.error) throw extractApiError(telRes.response.status, telRes.error);
    if (hisRes.error) throw extractApiError(hisRes.response.status, hisRes.error);
    if (notifReadyRes.error) throw extractApiError(notifReadyRes.response.status, notifReadyRes.error);
    if (notifListRes.error) throw extractApiError(notifListRes.response.status, notifListRes.error);

    return {
      telephony: {
        telephonyProvider: telRes.data.telephony_provider,
        telephonyEnabled: telRes.data.telephony_enabled ?? false,
        livekitSipInboundEnabled: telRes.data.livekit_sip_inbound_enabled ?? false,
        localVoiceWorkerReady: telRes.data.local_voice_worker_ready,
        livekitConnectivityReady: telRes.data.livekit_connectivity_ready,
        sipTrunkReady: telRes.data.sip_trunk_ready,
        inboundDispatchReady: telRes.data.inbound_dispatch_ready,
        humanTransferReady: telRes.data.human_transfer_ready,
        pstnOperational: telRes.data.pstn_operational,
        fallbackDidConfigured: telRes.data.fallback_did_configured,
        capabilities: telRes.data.capabilities ?? {},
        detail: telRes.data.detail,
      },
      his: {
        providerMode: hisRes.data.provider_mode,
        configured: hisRes.data.configured,
        operational: hisRes.data.operational,
        fhirBaseUrlConfigured: hisRes.data.fhir_base_url_configured,
        detail: hisRes.data.detail,
      },
      notifications: {
        notificationProviderMode: notifReadyRes.data.notification_provider_mode,
        eventTriggersEnabled: notifReadyRes.data.event_triggers_enabled,
        channels: notifReadyRes.data.channels as Record<string, Record<string, unknown>>,
        limitations: notifReadyRes.data.limitations,
      },
      recentNotifications: (notifListRes.data.items ?? []).map((n) => ({
        notificationId: n.notification_id,
        patientId: n.patient_id,
        channel: n.channel,
        templateCode: n.template_code ?? null,
        status: n.status,
        providerName: n.provider_name ?? null,
        providerMessageId: n.provider_message_id ?? null,
        destinationMasked: n.destination_masked ?? null,
        retryCount: n.retry_count ?? 0,
        lastError: n.last_error ?? null,
        deliveredAt: n.delivered_at ?? null,
        triggerEvent: n.trigger_event ?? null,
        createdAt: n.created_at,
      })),
    };
  }

  async retryNotification(notificationId: string): Promise<NotificationHistoryItem> {
    const res = await this.client.POST("/notifications/{notification_id}/retry", {
      params: {
        header: { "X-Hospital-ID": this.config.hospitalId },
        path: { notification_id: notificationId },
      },
    });
    if (res.error) throw extractApiError(res.response.status, res.error);
    const n = res.data;
    return {
      notificationId: n.notification_id,
      patientId: n.patient_id,
      channel: n.channel,
      templateCode: n.template_code ?? null,
      status: n.status,
      providerName: n.provider_name ?? null,
      providerMessageId: n.provider_message_id ?? null,
      destinationMasked: n.destination_masked ?? null,
      retryCount: n.retry_count ?? 0,
      lastError: n.last_error ?? null,
      deliveredAt: n.delivered_at ?? null,
      triggerEvent: n.trigger_event ?? null,
      createdAt: n.created_at,
    };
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

