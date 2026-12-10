import type { CallSessionRecord } from "../types/supervisor";
import type { ComputedDashboardMetrics } from "../utils/metrics";

interface OverviewBarProps {
  metrics: ComputedDashboardMetrics;
  calls: readonly CallSessionRecord[];
  isDemoData: boolean;
  appointmentsBookedToday?: number;
}

export function OverviewBar({
  metrics,
  calls,
  isDemoData,
  appointmentsBookedToday,
}: OverviewBarProps) {
  const inProgressJourneys = calls.filter(
    (c) => c.callStatus === "active" || c.callStatus === "escalated",
  ).length;
  const bookedDisplay =
    appointmentsBookedToday !== undefined
      ? Math.max(appointmentsBookedToday, metrics.appointmentsBooked)
      : metrics.appointmentsBooked;

  const cards = [
    {
      label: "Active Calls",
      value: String(metrics.activeCalls),
      hint: `${inProgressJourneys} journeys in progress`,
      alert: false,
    },
    {
      label: "Total Calls",
      value: String(metrics.totalCalls),
      hint: `${metrics.completedJourneys} completed`,
      alert: false,
    },
    {
      label: "Completed Journeys",
      value: String(metrics.completedJourneys),
      hint: metrics.totalCalls > 0 ? "Session lifecycle closed" : "Awaiting calls",
      alert: false,
    },
    {
      label: "Appointments Booked",
      value: String(bookedDisplay),
      hint:
        appointmentsBookedToday !== undefined
          ? `${appointmentsBookedToday} recorded today`
          : "From active call records",
      alert: false,
    },
    {
      label: "Pending Escalations",
      value: String(metrics.pendingEscalations),
      hint: metrics.pendingEscalations > 0 ? "Requires supervisor review" : "Queue clear",
      alert: metrics.pendingEscalations > 0,
    },
    {
      label: "Failed Operations",
      value: metrics.failedOperations !== null ? String(metrics.failedOperations) : "N/A",
      hint: metrics.failedOperations === null ? "No tool error telemetry" : "Tool execution errors",
      alert: (metrics.failedOperations ?? 0) > 0,
    },
    {
      label: "Avg Response Latency",
      value:
        metrics.avgResponseLatencyMs !== null
          ? `${metrics.avgResponseLatencyMs} ms`
          : "N/A",
      hint: metrics.avgResponseLatencyMs === null ? "Measured per live voice turn" : "Mean turn response",
      alert: false,
    },
  ];

  return (
    <section aria-label="Operations Overview">
      <div className="kpi-grid">
        {cards.map((card) => (
          <div
            key={card.label}
            className={`kpi-card ${card.alert ? "kpi-card-alert" : ""}`}
          >
            <div className="kpi-label">
              {card.label} {isDemoData ? "(Demo)" : ""}
            </div>
            <div className="kpi-value">{card.value}</div>
            <div className="kpi-hint">{card.hint}</div>
          </div>
        ))}
      </div>
    </section>
  );
}
