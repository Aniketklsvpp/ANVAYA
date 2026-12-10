import type {
  CallSessionRecord,
  ConnectionState,
  DashboardEvent,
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

/**
 * Abstract API interface for the ANVAYA Supervisor Dashboard.
 * Person 1's OpenAPI-backed HTTP client will implement this interface once
 * contracts/openapi.yaml is published.
 */
export interface SupervisorApiClient {
  readonly isDemoAdapter: boolean;
  fetchSnapshot(): Promise<SupervisorSnapshot>;
  fetchCallDetails?(
    callId: string,
    journeyId?: string,
  ): Promise<
    Partial<Pick<CallSessionRecord, "journeyHistory" | "toolCalls" | "extractedInfo" | "language">>
  >;
  fetchOperationalAvailability?(params: {
    dateFrom: string;
    dateTo: string;
    departmentId?: string;
  }): Promise<OperationalAvailabilityData>;
  acknowledgeEscalation(escalationId: string, staffName: string): Promise<void>;
  resolveEscalation(
    escalationId: string,
    staffName: string,
    resolutionNotes?: string,
  ): Promise<void>;
  fetchKnowledgeStatus?(): Promise<KnowledgeSubsystemStatus>;
  fetchKnowledgeDocuments?(): Promise<KnowledgeDocumentItem[]>;
  ingestKnowledgeDocument?(payload: {
    title: string;
    category: KnowledgeCategory;
    language: string;
    content: string;
    sourceFormat: "txt" | "md" | "text";
    sourceFilename?: string | null;
    submitForApproval?: boolean;
  }): Promise<KnowledgeDocumentItem>;
  reviewKnowledgeDocument?(
    documentId: string,
    action: "APPROVE" | "REJECT" | "ARCHIVE",
    rejectionReason?: string,
  ): Promise<KnowledgeDocumentItem>;
  testKnowledgeQuery?(params: {
    query: string;
    category?: KnowledgeCategory;
    language?: string;
  }): Promise<KnowledgeQueryTestResult>;
  requestEscalationTransfer?(
    escalationId: string,
    destinationType: string,
    notes?: string,
  ): Promise<TransferActionResult>;
  fetchIntegrationsSnapshot?(): Promise<IntegrationsSnapshot>;
  retryNotification?(notificationId: string): Promise<NotificationHistoryItem>;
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

