import type { ComputedDashboardMetrics } from "../utils/metrics";

interface AnalyticsPanelProps {
  metrics: ComputedDashboardMetrics;
  escalationCount: number;
  isDemoData: boolean;
}

export function AnalyticsPanel({
  metrics,
  escalationCount,
  isDemoData,
}: AnalyticsPanelProps) {
  const rows = [
    { label: "Total Calls", value: String(metrics.totalCalls) },
    { label: "Completed Patient Journeys", value: String(metrics.completedJourneys) },
    {
      label: "Booking Completion Rate",
      value:
        metrics.bookingCompletionRatePct !== null
          ? `${metrics.bookingCompletionRatePct}%`
          : "N/A",
    },
    { label: "Escalation Count", value: String(escalationCount) },
    {
      label: "Failed Operations",
      value: metrics.failedOperations !== null ? String(metrics.failedOperations) : "N/A",
    },
    {
      label: "Average Response Latency",
      value:
        metrics.avgResponseLatencyMs !== null
          ? `${metrics.avgResponseLatencyMs} ms`
          : "N/A",
    },
    {
      label: "Notification Outcomes (Sent / Failed)",
      value:
        metrics.notificationSentCount !== null &&
        metrics.notificationFailedCount !== null
          ? `${metrics.notificationSentCount} sent / ${metrics.notificationFailedCount} failed`
          : "N/A",
    },
  ];

  return (
    <section className="panel" aria-label="Operational Analytics">
      <div className="panel-header">
        <h2 className="panel-title">
          Operational Analytics {isDemoData ? "(Computed from Demo Records)" : ""}
        </h2>
      </div>
      <table className="data-table">
        <thead>
          <tr>
            <th>Metric</th>
            <th>Value</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label}>
              <td>{r.label}</td>
              <td className="mono">
                <strong>{r.value}</strong>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

