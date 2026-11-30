export type JourneyStage =
  | "identification"
  | "verification"
  | "registration"
  | "pre_visit_intake"
  | "appointment"
  | "preparation"
  | "in_hospital_coordination"
  | "follow_up"
  | "escalation";

export const JOURNEY_STAGE_ORDER: readonly JourneyStage[] = [
  "identification",
  "verification",
  "registration",
  "pre_visit_intake",
  "appointment",
  "preparation",
  "in_hospital_coordination",
  "follow_up",
  "escalation",
] as const;

export type LanguageCode = "en" | "hi" | "hinglish";

export type CallStatus = "active" | "escalated" | "completed" | "disconnected";

export type ConnectionState =
  | "demo_mock"
  | "connecting"
  | "connected"
  | "reconnecting"
  | "disconnected"
  | "auth_failed"
  | "error";

export interface TranscriptEntry {
  id: string;
  speaker: "caller" | "anvaya" | "system";
  text: string;
  timestamp: string;
  language: LanguageCode;
  interrupted?: boolean;
}

export interface ToolCallRecord {
  id: string;
  toolName: string;
  status: "succeeded" | "failed" | "retrying" | "pending_confirmation";
  latencyMs: number;
  timestamp: string;
  summary: string;
  errorMessage?: string;
}

export interface JourneyEvent {
  stage: JourneyStage;
  timestamp: string;
  note: string;
}

export interface CallSessionRecord {
  callRef: string;
  hospitalName: string;
  branchName: string;
  startTime: string;
  durationSeconds: number;
  language: LanguageCode;
  conversationStatus: string;
  currentJourneyStage: JourneyStage;
  currentOperation: string;
  callStatus: CallStatus;
  patientVerified: boolean;
  verifiedPatientRef?: string;
  responseLatencyMs: number | null;
  extractedInfo: Record<string, string>;
  journeyHistory: JourneyEvent[];
  transcript: TranscriptEntry[];
  toolCalls: ToolCallRecord[];
  bookingCompleted: boolean;
  notificationOutcome?: "sent" | "pending" | "failed";
}

export interface EscalationAlert {
  id: string;
  callRef: string;
  reason: string;
  urgencyClassification: string;
  callSummary: string;
  verifiedPatientInfo: string | null;
  completedActions: string[];
  handoffStatus: "queued" | "acknowledged" | "transferred" | "failed";
  assignedStaff: string | null;
  createdAt: string;
}

export type AuditCategory =
  | "verification"
  | "registration"
  | "appointment_created"
  | "appointment_rescheduled"
  | "appointment_cancelled"
  | "tool_action"
  | "safety_trigger"
  | "escalation"
  | "notification";

export interface AuditLogEntry {
  id: string;
  timestamp: string;
  callRef: string;
  category: AuditCategory;
  actor: "anvaya_voice" | "safety_engine" | "backend_tool" | "supervisor";
  outcome: "success" | "blocked" | "escalated" | "failed";
  summary: string;
}

export interface OverviewExtras {
  activeCallsCount?: number;
  openEscalationsCount?: number;
  criticalEscalationsCount?: number;
  appointmentsBookedToday?: number;
}

export interface SupervisorSnapshot {
  isDemoData: boolean;
  calls: CallSessionRecord[];
  escalations: EscalationAlert[];
  auditLogs: AuditLogEntry[];
  overview?: OverviewExtras;
}

export type ContractRealtimeEventType =
  | "call.started"
  | "call.ended"
  | "journey.transitioned"
  | "safety.flagged"
  | "escalation.created"
  | "escalation.resolved"
  | "appointment.booked"
  | "appointment.rescheduled"
  | "appointment.cancelled"
  | "queue.updated";

export interface ContractRealtimeEvent {
  event_id: string;
  event_type: ContractRealtimeEventType;
  hospital_id: string;
  branch_id?: string | null;
  occurred_at: string;
  payload: Record<string, unknown>;
}

export type DashboardEvent =
  | { type: "call_updated"; call: CallSessionRecord }
  | { type: "escalation_created"; alert: EscalationAlert }
  | { type: "audit_appended"; entry: AuditLogEntry }
  | { type: "contract_event"; event: ContractRealtimeEvent }
  | { type: "connection_state"; state: ConnectionState };

