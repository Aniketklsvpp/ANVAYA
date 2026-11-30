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
  failedOperations: number;
  bookingCompletionRatePct: number | null;
  avgResponseLatencyMs: number | null;
  notificationSentCount: number;
  notificationFailedCount: number;
}

/**
 * Compute all KPI and analytics metrics strictly from actual session/alert records.
 * Returns null for rates/averages when denominator is zero (never hardcodes fake stats).
 */
export function computeDashboardMetrics(
  calls: readonly CallSessionRecord[],
  escalations: readonly EscalationAlert[],
): ComputedDashboardMetrics {
  const totalCalls = calls.length;
  const activeCalls = calls.filter((c) => c.callStatus === "active").length;
  const completedJourneys = calls.filter((c) => c.callStatus === "completed").length;
  const appointmentsBooked = calls.filter((c) => c.bookingCompleted).length;
  const pendingEscalations = escalations.filter(
    (e) => e.handoffStatus === "queued",
  ).length;

  const failedOperations = calls.reduce(
    (sum, call) =>
      sum + call.toolCalls.filter((tc) => tc.status === "failed").length,
    0,
  );

  const latencies = calls
    .map((c) => c.responseLatencyMs)
    .filter((v): v is number => v !== null);

  const avgResponseLatencyMs =
    latencies.length > 0
      ? Math.round(latencies.reduce((a, b) => a + b, 0) / latencies.length)
      : null;

  const bookingCompletionRatePct =
    totalCalls > 0 ? Math.round((appointmentsBooked / totalCalls) * 100) : null;

  const notificationSentCount = calls.filter(
    (c) => c.notificationOutcome === "sent",
  ).length;
  const notificationFailedCount = calls.filter(
    (c) => c.notificationOutcome === "failed",
  ).length;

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

