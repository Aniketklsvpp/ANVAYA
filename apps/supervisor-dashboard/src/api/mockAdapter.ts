import type { RealtimeEventClient, SupervisorApiClient } from "./client";
import type {
  AuditLogEntry,
  CallSessionRecord,
  ConnectionState,
  DashboardEvent,
  EscalationAlert,
  SupervisorSnapshot,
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
    conversationStatus: "Escalated to triage nurse",
    currentJourneyStage: "escalation",
    currentOperation: "Human handoff active",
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
        text: "I cannot provide medical advice, diagnoses, or treatment recommendations. Please stay on the line while I initiate a transfer to our medical staff.",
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
        summary: "Queued to Emergency Triage Desk",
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
    completedActions: ["safety_evaluate -> ESCALATE", "request_human_handoff -> queued"],
    handoffStatus: "queued",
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
    summary: "Structured handoff alert ESC-901 dispatched to supervisor console.",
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

  async acknowledgeEscalation(escalationId: string, staffName: string): Promise<void> {
    this.escalations = this.escalations.map((item) =>
      item.id === escalationId
        ? { ...item, handoffStatus: "acknowledged", assignedStaff: staffName }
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
        ? { ...item, handoffStatus: "transferred", assignedStaff: staffName }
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

