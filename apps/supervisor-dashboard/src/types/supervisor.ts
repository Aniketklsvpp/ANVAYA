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

export type LanguageCode = "en" | "hi" | "hinglish" | "kn" | "kanglish";

export type CallStatus =
  | "active"
  | "escalated"
  | "transferred"
  | "completed"
  | "disconnected";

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
  latencyMs: number | null;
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
  status: "OPEN" | "CLAIMED" | "RESOLVED" | "CLOSED";
  assignedStaff: string | null;
  createdAt: string;
  transferState?: string;
  transferDestinationType?: string | null;
  transferTarget?: string | null;
  transferFailureReason?: string | null;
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
  | "patient.verified"
  | "journey.transitioned"
  | "safety.flagged"
  | "escalation.created"
  | "escalation.resolved"
  | "escalation.transfer_updated"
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

export interface OperationalDepartment {
  id: string;
  name: string;
  code: string;
}

export interface OperationalDoctor {
  id: string;
  fullName: string;
  departmentName: string;
  specialization: string;
  languages: string[];
  acceptingNewPatients: boolean;
}

export interface OperationalSlot {
  slotId: string;
  doctorId: string;
  doctorName: string;
  departmentName: string;
  localDate: string;
  localStartTime: string;
  consultationType: string;
  available: boolean;
}

export interface OperationalAvailabilityData {
  departments: OperationalDepartment[];
  doctors: OperationalDoctor[];
  slots: OperationalSlot[];
  branchScoped: boolean;
}

export type KnowledgeCategory =
  | "GENERAL"
  | "VISITING_HOURS"
  | "PREPARATION"
  | "INSURANCE"
  | "DIRECTIONS"
  | "BILLING_POLICY";

export type KnowledgeDocumentLifecycle =
  | "UPLOADED"
  | "PENDING_APPROVAL"
  | "APPROVED"
  | "REJECTED"
  | "ARCHIVED";

export interface KnowledgeDocumentItem {
  documentId: string;
  hospitalId: string;
  branchId?: string | null;
  title: string;
  category: KnowledgeCategory | string;
  language: string;
  status: KnowledgeDocumentLifecycle;
  isApproved: boolean;
  version: number;
  sourceFormat: string;
  sourceFilename?: string | null;
  chunkCount: number;
  embeddedChunkCount: number;
  submittedBy?: string | null;
  approvedBy?: string | null;
  rejectionReason?: string | null;
  ingestionError?: string | null;
  promptInjectionWarnings: string[];
  ingestedAt: string;
  lastVerifiedAt: string;
}

export interface KnowledgeSubsystemStatus {
  pgvectorAvailable: boolean;
  pgvectorInstalled: boolean;
  pgvectorActivationHint: string;
  embeddingProvider: string;
  embeddingModel: string;
  embeddingDimensions: number;
  embeddingsReady: boolean;
  keywordFallbackActive: boolean;
  totalDocuments: number;
  approvedDocuments: number;
  pendingDocuments: number;
  totalChunks: number;
  embeddedChunksMatchingModel: number;
}

export interface KnowledgeQueryCitation {
  documentId: string;
  title: string;
  category: string;
  content: string;
  confidence: number;
  lastVerifiedAt: string;
  sectionHeading?: string | null;
  pageNumber?: number | null;
  retrievalMode?: string | null;
}

export interface KnowledgeQueryTestResult {
  found: boolean;
  answerPolicy: "USE_ONLY_APPROVED_SNIPPETS" | "DO_NOT_FABRICATE";
  retrievalMode?: string | null;
  fallbackMessage?: string | null;
  snippets: KnowledgeQueryCitation[];
}

export interface TelephonyReadinessItem {
  telephonyProvider: string;
  telephonyEnabled?: boolean;
  livekitSipInboundEnabled?: boolean;
  localVoiceWorkerReady: boolean;
  livekitConnectivityReady: boolean;
  sipTrunkReady: boolean;
  inboundDispatchReady: boolean;
  humanTransferReady: boolean;
  pstnOperational: boolean;
  fallbackDidConfigured: boolean;
  capabilities?: Record<string, boolean>;
  detail: string;
}

export interface HISReadinessItem {
  providerMode: string;
  configured: boolean;
  operational: boolean;
  fhirBaseUrlConfigured: boolean;
  detail: string;
}

export interface NotificationReadinessItem {
  notificationProviderMode: string;
  eventTriggersEnabled: boolean;
  channels: Record<string, Record<string, unknown>>;
  limitations: string[];
}

export interface NotificationHistoryItem {
  notificationId: string;
  patientId: string;
  channel: string;
  templateCode?: string | null;
  status: string;
  providerName?: string | null;
  providerMessageId?: string | null;
  destinationMasked?: string | null;
  retryCount: number;
  lastError?: string | null;
  deliveredAt?: string | null;
  triggerEvent?: string | null;
  createdAt: string;
}

export interface IntegrationsSnapshot {
  telephony: TelephonyReadinessItem;
  his: HISReadinessItem;
  notifications: NotificationReadinessItem;
  recentNotifications: NotificationHistoryItem[];
}

export interface TransferActionResult {
  escalationId: string;
  transferState: string;
  destinationMasked?: string | null;
  failureReason?: string | null;
  fallbackInstructions: string;
}

