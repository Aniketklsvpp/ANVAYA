import { MOTION_CONFIG } from "../motion/timing";
import type { CallSessionRecord } from "../types/supervisor";
import type { ComputedDashboardMetrics } from "../utils/metrics";
import { CountUp } from "./ui/CountUp";
import {
  IconActivity,
  IconAlertTriangle,
  IconCheckCircle,
  IconPhone,
} from "./ui/Icons";

interface OverviewBarProps {
  metrics: ComputedDashboardMetrics;
  calls: readonly CallSessionRecord[];
  isDemoData: boolean;
  appointmentsBookedToday?: number;
}

export function OverviewBar({
  metrics,
  appointmentsBookedToday,
}: OverviewBarProps) {
  const bookedTarget =
    appointmentsBookedToday !== undefined
      ? Math.max(appointmentsBookedToday, metrics.appointmentsBooked)
      : metrics.appointmentsBooked;
  const failedOpsCount = metrics.failedOperations ?? 0;
  const hasPendingEsc = metrics.pendingEscalations > 0;
  const hasFailedOps = failedOpsCount > 0;

  const cards = [
    {
      label: "Active Calls",
      tag: "LIVE",
      icon: <IconPhone size={15} />,
      value: metrics.activeCalls,
      unit: "CALLS",
      pillText: `${metrics.activeCalls} active · ${metrics.completedJourneys} completed`,
      pillTone: "neutral" as const,
      footerLeft: (
        <>
          Total Calls: <CountUp to={metrics.totalCalls} duration={MOTION_CONFIG.countDurationSec} /> (
          {metrics.completedJourneys} done)
        </>
      ),
      footerRight: metrics.activeCalls > 0 ? "ACTIVE" : "IDLE",
      footerTone: metrics.activeCalls > 0 ? ("ok" as const) : ("neutral" as const),
    },
    {
      label: "Appointments Booked",
      tag: "TODAY",
      icon: <IconCheckCircle size={15} />,
      value: bookedTarget,
      unit: "SLOTS",
      pillText:
        appointmentsBookedToday !== undefined
          ? `${appointmentsBookedToday} recorded today`
          : "From active call records",
      pillTone: "neutral" as const,
      footerLeft: "Active records",
      footerRight: bookedTarget > 0 ? "SCHEDULED" : "NONE",
      footerTone: "neutral" as const,
    },
    {
      label: "Pending Escalations",
      tag: "QUEUE",
      icon: <IconAlertTriangle size={15} />,
      iconCoral: hasPendingEsc,
      value: metrics.pendingEscalations,
      unit: "OPEN",
      pillText: hasPendingEsc ? "Awaiting supervisor" : "Queue clear",
      pillTone: hasPendingEsc ? ("coral" as const) : ("neutral" as const),
      footerLeft: hasPendingEsc ? "Unclaimed queue" : "All resolved",
      footerRight: hasPendingEsc ? "PRIORITY" : "CLEAR",
      footerTone: hasPendingEsc ? ("coral" as const) : ("ok" as const),
    },
    {
      label: "Avg Response Latency",
      tag: "LATENCY",
      icon: <IconActivity size={15} />,
      value: metrics.avgResponseLatencyMs,
      unit: metrics.avgResponseLatencyMs !== null ? "MS" : "",
      pillText:
        hasFailedOps
          ? `${failedOpsCount} tool failures`
          : metrics.avgResponseLatencyMs !== null
            ? "Mean turn response"
            : "Awaiting live turns",
      pillTone: hasFailedOps ? ("warn" as const) : ("neutral" as const),
      footerLeft: (
        <>
          Failed: <CountUp to={metrics.failedOperations} duration={MOTION_CONFIG.countDurationSec} />
        </>
      ),
      footerRight: hasFailedOps ? "DEGRADED" : "HEALTHY",
      footerTone: hasFailedOps ? ("danger" as const) : ("ok" as const),
    },
  ];

  return (
    <section aria-label="Operations Overview">
      <div className="kpi-grid">
        {cards.map((card) => (
          <div key={card.label} className="kpi-card">
            <div className="kpi-card-top">
              <span className="kpi-label-group">
                <span
                  className={`kpi-icon ${"iconCoral" in card && card.iconCoral ? "kpi-icon--coral" : ""}`}
                  aria-hidden="true"
                >
                  {card.icon}
                </span>
                <span className="kpi-label">{card.label}</span>
              </span>
              <span className="kpi-tag">{card.tag}</span>
            </div>

            <div className="kpi-hero">
              <div className="kpi-value-row">
                <span className="kpi-value">
                  <CountUp to={card.value} duration={MOTION_CONFIG.countDurationSec} />
                </span>
                {card.unit && <span className="kpi-unit">{card.unit}</span>}
              </div>
              <div className={`kpi-context-pill kpi-context-pill--${card.pillTone}`}>
                {card.pillText}
              </div>
            </div>

            <div className="kpi-divider" aria-hidden="true" />

            <div className="kpi-footer">
              <span className="kpi-hint">{card.footerLeft}</span>
              <span className={`kpi-status kpi-status--${card.footerTone}`}>
                {card.footerRight}
              </span>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
