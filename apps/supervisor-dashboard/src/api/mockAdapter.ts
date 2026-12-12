import type { RealtimeEventClient, SupervisorApiClient } from "./client";
import type {
  AuditLogEntry,
  CallSessionRecord,
  ConnectionState,
  DashboardEvent,
  EscalationAlert,
  IntegrationsSnapshot,
  KnowledgeCategory,
  KnowledgeDocumentItem,
  KnowledgeQueryTestResult,
  KnowledgeSubsystemStatus,
  NotificationHistoryItem,
  OperationalAvailabilityData,
  SupervisorSnapshot,
  TransferActionResult,
} from "../types/supervisor";

const DEMO_CALLS: CallSessionRecord[] = [
  {
    callRef: "CALL-2026-1041",
    hospitalName: "ANVAYA Multispeciality",
    branchName: "Bengaluru Central",
    startTime: "15:40:12",
    durationSeconds: 184,
    language: "hinglish",
    conversationStatus: "Awaiting confirmation",
    currentJourneyStage: "appointment",
    currentOperation: "Confirming Cardiology slot",
    callStatus: "active",
    patientVerified: true,
    verifiedPatientRef: "PT-88412 (Verified)",
    responseLatencyMs: 620,
    extractedInfo: {
      intent: "Reschedule appointment",
      department: "Cardiology",
      preferredWindow: "Tomorrow 10:30 AM",
      preparationNote: "Fasting lipid profile advisory",
    },
    journeyHistory: [
      { stage: "identification", timestamp: "15:40:14", note: "Caller greeted in Hinglish" },
      { stage: "verification", timestamp: "15:40:48", note: "OTP/Phone verification succeeded" },
      { stage: "appointment", timestamp: "15:42:10", note: "Slot selected, awaiting explicit yes" },
    ],
    transcript: [
      {
        id: "t1",
        speaker: "anvaya",
        text: "Namaste! ANVAYA Hospital Reception mein aapka swagat hai. Aaj main aapki kya help kar sakti hoon?",
        timestamp: "15:40:12",
        language: "hinglish",
      },
      {
        id: "t2",
        speaker: "caller",
        text: "Mera kal ka Cardiology appointment 10:30 AM shift karna hai.",
        timestamp: "15:40:25",
        language: "hinglish",
      },
      {
        id: "t3",
        speaker: "anvaya",
        text: "Sure, main aapka Cardiology slot kal 10:30 AM ke liye reschedule kar sakti hoon. Kya main confirm kar doon?",
        timestamp: "15:42:10",
        language: "hinglish",
      },
    ],
    toolCalls: [
      {
        id: "tc1",
        toolName: "verify_patient_identity",
        status: "succeeded",
        latencyMs: 145,
        timestamp: "15:40:48",
        summary: "Patient PT-88412 verified",
      },
      {
        id: "tc2",
        toolName: "check_department_availability",
        status: "succeeded",
        latencyMs: 210,
        timestamp: "15:41:55",
        summary: "Cardiology 10:30 AM slot available",
      },
    ],
    bookingCompleted: false,
    notificationOutcome: "pending",
  },
  {
    callRef: "CALL-2026-1040",
    hospitalName: "ANVAYA Multispeciality",
    branchName: "Bengaluru Central",
    startTime: "15:36:05",
    durationSeconds: 92,
    language: "en",
    conversationStatus: "Escalation request recorded",
    currentJourneyStage: "escalation",
    currentOperation: "Escalation record awaiting staff review",
    callStatus: "escalated",
    patientVerified: false,
    responseLatencyMs: 410,
    extractedInfo: {
      reportedSymptom: "Chest tightness & shortness of breath",
      safetyDecision: "ESCALATE",
    },
    journeyHistory: [
      { stage: "identification", timestamp: "15:36:06", note: "Inbound call started" },
      { stage: "escalation", timestamp: "15:36:32", note: "Deterministic safety engine triggered ESCALATE" },
    ],
    transcript: [
      {
        id: "t4",
        speaker: "caller",
        text: "I have severe chest pain since morning, what tablet should I take?",
        timestamp: "15:36:28",
        language: "en",
      },
      {
        id: "t5",
        speaker: "anvaya",
        text: "I cannot provide medical advice, diagnoses, or treatment recommendations. A request for staff assistance has been recorded, but this does not connect your call to staff. If this may be an emergency, call 108 immediately.",
        timestamp: "15:36:33",
        language: "en",
      },
    ],
    toolCalls: [
      {
        id: "tc3",
        toolName: "safety_evaluate",
        status: "succeeded",
        latencyMs: 38,
        timestamp: "15:36:30",
        summary: "ESCALATE: red-flag symptom detected",
      },
      {
        id: "tc4",
        toolName: "request_human_handoff",
        status: "succeeded",
        latencyMs: 112,
        timestamp: "15:36:32",
        summary: "Escalation record created for supervisor review",
      },
    ],
    bookingCompleted: false,
    notificationOutcome: "sent",
  },
  {
    callRef: "CALL-2026-1039",
    hospitalName: "ANVAYA Multispeciality",
    branchName: "Indiranagar Clinic",
    startTime: "15:22:40",
    durationSeconds: 245,
    language: "hi",
    conversationStatus: "Completed",
    currentJourneyStage: "preparation",
    currentOperation: "Appointment & prep sent",
    callStatus: "completed",
    patientVerified: true,
    verifiedPatientRef: "PT-88399 (Verified)",
    responseLatencyMs: 580,
    extractedInfo: {
      intent: "New patient registration + Orthopedics booking",
      department: "Orthopedics",
      bookedSlot: "Today 05:00 PM",
    },
    journeyHistory: [
      { stage: "identification", timestamp: "15:22:42", note: "Hindi greeting" },
      { stage: "registration", timestamp: "15:24:05", note: "New patient registered" },
      { stage: "appointment", timestamp: "15:25:30", note: "Slot confirmed by backend" },
      { stage: "preparation", timestamp: "15:26:12", note: "Pre-visit instructions shared" },
    ],
    transcript: [
      {
        id: "t6",
        speaker: "caller",
        text: "नमस्ते, मुझे ऑर्थोपेडिक्स डॉक्टर से आज शाम मिलना है।",
        timestamp: "15:22:55",
        language: "hi",
      },
    ],
    toolCalls: [
      {
        id: "tc5",
        toolName: "register_patient",
        status: "succeeded",
        latencyMs: 260,
        timestamp: "15:24:05",
        summary: "Created PT-88399",
      },
      {
        id: "tc6",
        toolName: "book_appointment",
        status: "succeeded",
        latencyMs: 190,
        timestamp: "15:25:30",
        summary: "Confirmed APT-4402",
      },
    ],
    bookingCompleted: true,
    notificationOutcome: "sent",
  },
];

const DEMO_ESCALATIONS: EscalationAlert[] = [
  {
    id: "ESC-901",
    callRef: "CALL-2026-1040",
    reason: "Deterministic safety engine: red-flag cardiac symptom query",
    urgencyClassification: "URGENT (Backend Safety Engine)",
    callSummary: "Unverified caller reported chest pain since morning and asked for medication.",
    verifiedPatientInfo: null,
    completedActions: ["safety_evaluate -> ESCALATE", "escalation_record -> OPEN"],
    status: "OPEN",
    assignedStaff: null,
    createdAt: "15:36:32",
  },
];

const DEMO_AUDIT_LOGS: AuditLogEntry[] = [
  {
    id: "AUD-301",
    timestamp: "15:40:48",
    callRef: "CALL-2026-1041",
    category: "verification",
    actor: "backend_tool",
    outcome: "success",
    summary: "Caller verified as PT-88412 prior to accessing appointment details.",
  },
  {
    id: "AUD-302",
    timestamp: "15:36:30",
    callRef: "CALL-2026-1040",
    category: "safety_trigger",
    actor: "safety_engine",
    outcome: "escalated",
    summary: "Blocked autonomous advice; triggered immediate clinical escalation.",
  },
  {
    id: "AUD-303",
    timestamp: "15:36:32",
    callRef: "CALL-2026-1040",
    category: "escalation",
    actor: "anvaya_voice",
    outcome: "escalated",
    summary: "Escalation record ESC-901 published to the supervisor console.",
  },
  {
    id: "AUD-304",
    timestamp: "15:25:30",
    callRef: "CALL-2026-1039",
    category: "appointment_created",
    actor: "backend_tool",
    outcome: "success",
    summary: "Booked Orthopedics APT-4402 for PT-88399 after explicit confirmation.",
  },
  {
    id: "AUD-305",
    timestamp: "15:26:15",
    callRef: "CALL-2026-1039",
    category: "notification",
    actor: "backend_tool",
    outcome: "success",
    summary: "Pre-visit preparation SMS dispatched to PT-88399.",
  },
];

export class MockSupervisorAdapter implements SupervisorApiClient, RealtimeEventClient {
  readonly isDemoAdapter = true;

  private calls: CallSessionRecord[] = structuredClone(DEMO_CALLS);
  private escalations: EscalationAlert[] = structuredClone(DEMO_ESCALATIONS);
  private auditLogs: AuditLogEntry[] = structuredClone(DEMO_AUDIT_LOGS);

  async fetchSnapshot(): Promise<SupervisorSnapshot> {
    return {
      isDemoData: true,
      calls: structuredClone(this.calls),
      escalations: structuredClone(this.escalations),
      auditLogs: structuredClone(this.auditLogs),
    };
  }

  async fetchOperationalAvailability(params: {
    dateFrom: string;
    dateTo: string;
    departmentId?: string;
  }): Promise<OperationalAvailabilityData> {
    const departments = [
      { id: "demo-card", name: "Cardiology", code: "CARD" },
      { id: "demo-orth", name: "Orthopedics", code: "ORTH" },
    ];
    const doctors = [
      {
        id: "demo-doc-1",
        fullName: "Dr. Arjun Rao",
        departmentName: "Cardiology",
        specialization: "Interventional Cardiology",
        languages: ["en", "kn", "hi"],
        acceptingNewPatients: true,
      },
      {
        id: "demo-doc-2",
        fullName: "Dr. Meera Nair",
        departmentName: "Orthopedics",
        specialization: "Orthopedic Surgery",
        languages: ["en", "hi"],
        acceptingNewPatients: true,
      },
    ];
    const filteredDocs = params.departmentId
      ? doctors.filter((d) =>
          params.departmentId === "demo-card"
            ? d.departmentName === "Cardiology"
            : d.departmentName === "Orthopedics",
        )
      : doctors;
    const slots = [
      {
        slotId: "demo-slot-1",
        doctorId: "demo-doc-1",
        doctorName: "Dr. Arjun Rao",
        departmentName: "Cardiology",
        localDate: params.dateFrom,
        localStartTime: "10:30",
        consultationType: "IN_PERSON",
        available: true,
      },
      {
        slotId: "demo-slot-2",
        doctorId: "demo-doc-2",
        doctorName: "Dr. Meera Nair",
        departmentName: "Orthopedics",
        localDate: params.dateFrom,
        localStartTime: "14:00",
        consultationType: "TELECONSULT",
        available: true,
      },
    ].filter((s) =>
      params.departmentId
        ? params.departmentId === "demo-card"
          ? s.departmentName === "Cardiology"
          : s.departmentName === "Orthopedics"
        : true,
    );
    return {
      departments,
      doctors: filteredDocs,
      slots,
      branchScoped: true,
    };
  }

  async acknowledgeEscalation(escalationId: string, staffName: string): Promise<void> {
    this.escalations = this.escalations.map((item) =>
      item.id === escalationId
        ? { ...item, status: "CLAIMED", assignedStaff: staffName }
        : item,
    );
    this.auditLogs = [
      {
        id: `AUD-${Date.now()}`,
        timestamp: new Date().toTimeString().slice(0, 8),
        callRef:
          this.escalations.find((e) => e.id === escalationId)?.callRef ?? "UNKNOWN",
        category: "escalation",
        actor: "supervisor",
        outcome: "success",
        summary: `Escalation ${escalationId} acknowledged by ${staffName} (demo mode).`,
      },
      ...this.auditLogs,
    ];
  }

  async resolveEscalation(
    escalationId: string,
    staffName: string,
    resolutionNotes?: string,
  ): Promise<void> {
    this.escalations = this.escalations.map((item) =>
      item.id === escalationId
        ? { ...item, status: "RESOLVED", assignedStaff: staffName }
        : item,
    );
    this.auditLogs = [
      {
        id: `AUD-${Date.now()}`,
        timestamp: new Date().toTimeString().slice(0, 8),
        callRef:
          this.escalations.find((e) => e.id === escalationId)?.callRef ?? "UNKNOWN",
        category: "escalation",
        actor: "supervisor",
        outcome: "success",
        summary: `Escalation ${escalationId} resolved by ${staffName}${resolutionNotes ? `: ${resolutionNotes}` : ""} (demo mode).`,
      },
      ...this.auditLogs,
    ];
  }

  private knowledgeDocs: KnowledgeDocumentItem[] = [
    {
      documentId: "demo-doc-1",
      hospitalId: "demo-hospital",
      branchId: null,
      title: "ICU Visitor Policy — Bannerghatta Campus (Demo)",
      category: "VISITING_HOURS",
      language: "en",
      status: "APPROVED",
      isApproved: true,
      version: 1,
      sourceFormat: "md",
      sourceFilename: "icu-visiting-hours.md",
      chunkCount: 1,
      embeddedChunkCount: 1,
      submittedBy: "demo-supervisor",
      approvedBy: "demo-supervisor",
      rejectionReason: null,
      ingestionError: null,
      promptInjectionWarnings: [],
      ingestedAt: "2026-12-01T09:00:00Z",
      lastVerifiedAt: "2026-12-01T09:05:00Z",
    },
    {
      documentId: "demo-doc-2",
      hospitalId: "demo-hospital",
      branchId: null,
      title: "Draft Unapproved Tariff Policy (Demo)",
      category: "BILLING_POLICY",
      language: "en",
      status: "PENDING_APPROVAL",
      isApproved: false,
      version: 1,
      sourceFormat: "txt",
      sourceFilename: "draft-tariff.txt",
      chunkCount: 1,
      embeddedChunkCount: 1,
      submittedBy: "demo-supervisor",
      approvedBy: null,
      rejectionReason: null,
      ingestionError: null,
      promptInjectionWarnings: [],
      ingestedAt: "2026-12-02T10:00:00Z",
      lastVerifiedAt: "2026-12-02T10:00:00Z",
    },
  ];

  async fetchKnowledgeStatus(): Promise<KnowledgeSubsystemStatus> {
    return {
      pgvectorAvailable: false,
      pgvectorInstalled: false,
      pgvectorActivationHint: "Demo mode: using mock synthetic knowledge documents.",
      embeddingProvider: "local_onnx",
      embeddingModel: "Xenova/multilingual-e5-small",
      embeddingDimensions: 384,
      embeddingsReady: true,
      keywordFallbackActive: true,
      totalDocuments: this.knowledgeDocs.length,
      approvedDocuments: this.knowledgeDocs.filter((d) => d.isApproved).length,
      pendingDocuments: this.knowledgeDocs.filter((d) => d.status === "PENDING_APPROVAL").length,
      totalChunks: this.knowledgeDocs.length,
      embeddedChunksMatchingModel: this.knowledgeDocs.length,
    };
  }

  async fetchKnowledgeDocuments(): Promise<KnowledgeDocumentItem[]> {
    return structuredClone(this.knowledgeDocs);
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
    const now = new Date().toISOString();
    const doc: KnowledgeDocumentItem = {
      documentId: `demo-doc-${Date.now()}`,
      hospitalId: "demo-hospital",
      branchId: null,
      title: payload.title,
      category: payload.category,
      language: payload.language,
      status: payload.submitForApproval === false ? "UPLOADED" : "PENDING_APPROVAL",
      isApproved: false,
      version: 1,
      sourceFormat: payload.sourceFormat,
      sourceFilename: payload.sourceFilename ?? null,
      chunkCount: 1,
      embeddedChunkCount: 1,
      submittedBy: "demo-supervisor",
      approvedBy: null,
      rejectionReason: null,
      ingestionError: null,
      promptInjectionWarnings: [],
      ingestedAt: now,
      lastVerifiedAt: now,
    };
    this.knowledgeDocs = [doc, ...this.knowledgeDocs];
    return structuredClone(doc);
  }

  async reviewKnowledgeDocument(
    documentId: string,
    action: "APPROVE" | "REJECT" | "ARCHIVE",
    rejectionReason?: string,
  ): Promise<KnowledgeDocumentItem> {
    const now = new Date().toISOString();
    this.knowledgeDocs = this.knowledgeDocs.map((d) => {
      if (d.documentId !== documentId) return d;
      if (action === "APPROVE") {
        return {
          ...d,
          status: "APPROVED",
          isApproved: true,
          approvedBy: "demo-supervisor",
          rejectionReason: null,
          lastVerifiedAt: now,
        };
      }
      if (action === "REJECT") {
        return {
          ...d,
          status: "REJECTED",
          isApproved: false,
          rejectionReason: rejectionReason ?? "Rejected in demo mode",
        };
      }
      return { ...d, status: "ARCHIVED", isApproved: false };
    });
    const found = this.knowledgeDocs.find((d) => d.documentId === documentId);
    if (!found) throw new Error("Demo knowledge document not found.");
    return structuredClone(found);
  }

  async testKnowledgeQuery(params: { query: string }): Promise<KnowledgeQueryTestResult> {
    const q = params.query.toLowerCase();
    const hit = this.knowledgeDocs.find(
      (d) => d.isApproved && d.title.toLowerCase().includes("icu") && q.includes("icu"),
    );
    if (!hit) {
      return {
        found: false,
        answerPolicy: "DO_NOT_FABRICATE",
        retrievalMode: "none",
        fallbackMessage: "No approved hospital policy found for this query; offer human desk transfer.",
        snippets: [],
      };
    }
    return {
      found: true,
      answerPolicy: "USE_ONLY_APPROVED_SNIPPETS",
      retrievalMode: "hybrid",
      fallbackMessage: null,
      snippets: [
        {
          documentId: hit.documentId,
          title: hit.title,
          category: hit.category,
          content: "ICU visiting hours are 11:00 AM to 12:00 PM and 5:00 PM to 6:00 PM daily.",
          confidence: 0.92,
          lastVerifiedAt: hit.lastVerifiedAt,
          sectionHeading: hit.title,
          retrievalMode: "hybrid",
        },
      ],
    };
  }

  private demoNotifications: NotificationHistoryItem[] = [
    {
      notificationId: "NOTIF-DEMO-01",
      patientId: "PT-88399",
      channel: "WHATSAPP",
      templateCode: "APPOINTMENT_CONFIRMED",
      status: "FAILED",
      providerName: "mock",
      destinationMasked: "+91****4310",
      retryCount: 1,
      lastError: "Mock provider: WhatsApp Cloud API credentials are not configured.",
      triggerEvent: "APPOINTMENT_BOOKED",
      createdAt: "2026-12-01T15:25:35Z",
    },
  ];

  async requestEscalationTransfer(
    escalationId: string,
    destinationType: string,
  ): Promise<TransferActionResult> {
    this.escalations = this.escalations.map((esc) =>
      esc.id === escalationId
        ? {
            ...esc,
            transferState: "TRANSFER_FAILED",
            transferDestinationType: destinationType,
            transferFailureReason: "Demo mode: SIP transfer is not configured locally.",
          }
        : esc,
    );
    return {
      escalationId,
      transferState: "TRANSFER_FAILED",
      destinationMasked: null,
      failureReason: "Demo mode: SIP transfer is not configured locally.",
      fallbackInstructions: "Call the hospital front desk manually in demo mode.",
    };
  }

  async fetchIntegrationsSnapshot(): Promise<IntegrationsSnapshot> {
    return {
      telephony: {
        telephonyProvider: "local_sim",
        telephonyEnabled: false,
        livekitSipInboundEnabled: false,
        localVoiceWorkerReady: true,
        livekitConnectivityReady: false,
        sipTrunkReady: false,
        inboundDispatchReady: false,
        humanTransferReady: false,
        pstnOperational: false,
        fallbackDidConfigured: false,
        capabilities: {
          inbound_did: true,
          sip_connectivity: false,
          livekit_compatible: false,
          caller_id_preservation: true,
          sip_refer_transfer: false,
          api_based_transfer: true,
          webhooks: true,
          call_recording_controls: false,
          call_lifecycle_events: true,
        },
        detail: "Demo simulator active; live SIP trunk and external PSTN carrier are not configured.",
      },
      his: {
        providerMode: "mock_his",
        configured: true,
        operational: true,
        fhirBaseUrlConfigured: false,
        detail: "Local seeded PostgreSQL HIS mode active; FHIR R4 base URL not configured.",
      },
      notifications: {
        notificationProviderMode: "mock",
        eventTriggersEnabled: true,
        channels: {
          WHATSAPP: { enabled: false, configured: false, status: "mock_or_unconfigured" },
          SMS: { mode: "mock", configured: false, status: "mock_or_unconfigured" },
          EMAIL: { mode: "mock", configured: false, status: "mock_or_unconfigured" },
        },
        limitations: [
          "Official Meta WhatsApp Cloud API requires Business Account & approved templates.",
          "SMS and Email require configured external provider credentials.",
        ],
      },
      recentNotifications: structuredClone(this.demoNotifications),
    };
  }

  async retryNotification(notificationId: string): Promise<NotificationHistoryItem> {
    this.demoNotifications = this.demoNotifications.map((n) =>
      n.notificationId === notificationId
        ? {
            ...n,
            retryCount: n.retryCount + 1,
            status: "FAILED",
            lastError: "Mock provider: live gateway not configured.",
          }
        : n,
    );
    const updated = this.demoNotifications.find((n) => n.notificationId === notificationId);
    if (!updated) throw new Error("Notification not found.");
    return structuredClone(updated);
  }

  connect(
    onEvent: (event: DashboardEvent) => void,
    onStateChange: (state: ConnectionState) => void,
  ): () => void {
    onStateChange("demo_mock");
    // Emit a lightweight heartbeat duration tick for active demo calls only.
    const timer = window.setInterval(() => {
      this.calls = this.calls.map((c) =>
        c.callStatus === "active"
          ? { ...c, durationSeconds: c.durationSeconds + 5 }
          : c,
      );
      const active = this.calls.find((c) => c.callStatus === "active");
      if (active) {
        onEvent({ type: "call_updated", call: structuredClone(active) });
      }
    }, 5000);

    return () => {
      window.clearInterval(timer);
    };
  }
}

