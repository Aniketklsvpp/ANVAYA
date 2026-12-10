import type {
  CallSessionRecord,
  EscalationAlert,
} from "../types/supervisor";

export interface ComputedDashboardMetrics {
  activeCalls: number;
  totalCalls: number;
  completedJourneys: number;
  appointmentsBooked: number;
  pendingEscalations: number;
  failedOperations: number | null;
  bookingCompletionRatePct: number | null;
  avgResponseLatencyMs: number | null;
  notificationSentCount: number | null;
  notificationFailedCount: number | null;
}

/**
 * Compute all KPI and analytics metrics strictly from actual session/alert records.
 * Returns null for metrics/rates absent from live snapshots (displayed as "N/A").
 */
export function computeDashboardMetrics(
  calls: readonly CallSessionRecord[],
  escalations: readonly EscalationAlert[],
  isDemoData: boolean = true,
  openEscalationsCount?: number,
): ComputedDashboardMetrics {
  const totalCalls = calls.length;
  const activeCalls = calls.filter((c) => c.callStatus === "active").length;
  const completedJourneys = calls.filter((c) => c.callStatus === "completed").length;
  const appointmentsBooked = calls.filter((c) => c.bookingCompleted).length;
  const pendingEscalations =
    openEscalationsCount ??
    escalations.filter((e) => e.status === "OPEN" || e.status === "CLAIMED").length;

  const hasToolTelemetry = isDemoData || calls.some((c) => c.toolCalls.length > 0);
  const failedOperations = hasToolTelemetry
    ? calls.reduce(
        (sum, call) =>
          sum + call.toolCalls.filter((tc) => tc.status === "failed").length,
        0,
      )
    : null;

  const latencies = calls
    .map((c) => c.responseLatencyMs)
    .filter((v): v is number => v !== null);

  const avgResponseLatencyMs =
    latencies.length > 0
      ? Math.round(latencies.reduce((a, b) => a + b, 0) / latencies.length)
      : null;

  const bookingCompletionRatePct =
    totalCalls > 0 ? Math.round((appointmentsBooked / totalCalls) * 100) : null;

  const hasNotificationTelemetry =
    isDemoData || calls.some((c) => c.notificationOutcome !== undefined);
  const notificationSentCount = hasNotificationTelemetry
    ? calls.filter((c) => c.notificationOutcome === "sent").length
    : null;
  const notificationFailedCount = hasNotificationTelemetry
    ? calls.filter((c) => c.notificationOutcome === "failed").length
    : null;

  return {
    activeCalls,
    totalCalls,
    completedJourneys,
    appointmentsBooked,
    pendingEscalations,
    failedOperations,
    bookingCompletionRatePct,
    avgResponseLatencyMs,
    notificationSentCount,
    notificationFailedCount,
  };
}

export function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

