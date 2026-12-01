import type { ComputedDashboardMetrics } from "../utils/metrics";

interface OverviewBarProps {
  metrics: ComputedDashboardMetrics;
  isDemoData: boolean;
}

export function OverviewBar({ metrics, isDemoData }: OverviewBarProps) {
  const cards = [
    { label: "Active Calls", value: String(metrics.activeCalls) },
    { label: "Total Calls", value: String(metrics.totalCalls) },
    { label: "Completed Journeys", value: String(metrics.completedJourneys) },
    { label: "Appointments Booked", value: String(metrics.appointmentsBooked) },
    { label: "Pending Escalations", value: String(metrics.pendingEscalations) },
    {
      label: "Failed Operations",
      value: metrics.failedOperations !== null ? String(metrics.failedOperations) : "N/A",
    },
    {
      label: "Avg Response Latency",
      value:
        metrics.avgResponseLatencyMs !== null
          ? `${metrics.avgResponseLatencyMs} ms`
          : "N/A",
    },
  ];

  return (
    <section aria-label="Operations Overview">
      <div className="kpi-grid">
        {cards.map((card) => (
          <div key={card.label} className="kpi-card">
            <div className="kpi-label">
              {card.label} {isDemoData ? "(Demo)" : ""}
            </div>
            <div className="kpi-value">{card.value}</div>
          </div>
        ))}
      </div>
    </section>
  );
}

