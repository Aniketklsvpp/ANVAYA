import { JOURNEY_STAGE_ORDER, type CallSessionRecord } from "../types/supervisor";
import { formatShortId, formatStageLabel, formatTimestampLabel } from "../utils/formatters";
import { IconActivity, IconAlertTriangle, IconCheckCircle, IconClock, IconShieldCheck } from "./ui/Icons";
import { EmptyState, StatusBadge } from "./ui/UiPrimitives";

interface PatientJourneyPanelProps {
  call: CallSessionRecord | null;
}

export function PatientJourneyPanel({ call }: PatientJourneyPanelProps) {
  if (!call) {
    return (
      <section className="panel" aria-label="Patient Journey">
        <h2 className="panel-title">Patient Journey</h2>
        <EmptyState
          icon={<IconActivity size={20} />}
          title="No call selected"
          description="Select a call to inspect its patient journey stages and transition timeline."
        />
      </section>
    );
  }

  const visitedStages = new Set(call.journeyHistory.map((e) => e.stage));

  return (
    <section className="panel" aria-label="Patient Journey">
      <div className="panel-header">
        <div>
          <h2 className="panel-title" title={call.callRef}>
            Patient Journey — {formatShortId(call.callRef)}
          </h2>
          <p className="panel-subtitle">Canonical orchestration milestones recorded in PostgreSQL.</p>
        </div>
        <StatusBadge
          tone={call.patientVerified ? "ok" : "neutral"}
          icon={call.patientVerified ? <IconShieldCheck size={12} /> : undefined}
          preserveCase
        >
          {call.patientVerified
            ? call.verifiedPatientRef ?? "Verified"
            : "Unverified Caller"}
        </StatusBadge>
      </div>

      <div className="journey-track">
        {JOURNEY_STAGE_ORDER.map((stage) => {
          const isCurrent = call.currentJourneyStage === stage;
          const isVisited = visitedStages.has(stage);
          const cls = isCurrent
            ? stage === "escalation"
              ? "journey-step escalated"
              : "journey-step current"
            : isVisited
              ? "journey-step visited"
              : "journey-step";

          const icon = isCurrent ? (
            stage === "escalation" ? (
              <IconAlertTriangle size={12} />
            ) : (
              <IconActivity size={12} />
            )
          ) : isVisited ? (
            <IconCheckCircle size={12} />
          ) : (
            <IconClock size={12} />
          );

          return (
            <div key={stage} className={cls}>
              <div style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                {icon}
                <span>{formatStageLabel(stage)}</span>
              </div>
            </div>
          );
        })}
      </div>

      <div className="panel-section-divider">
        <div className="kpi-label" style={{ marginBottom: 10 }}>
          Stage History
        </div>
        {call.journeyHistory.length === 0 ? (
          <div className="empty-state">No stage transition events recorded yet.</div>
        ) : (
          <div className="journey-history-box">
            {call.journeyHistory.map((evt, idx) => (
              <div key={`${evt.stage}-${idx}`} className="journey-history-row">
                <span className="mono muted-text tabular-nums" title={evt.timestamp}>
                  {formatTimestampLabel(evt.timestamp)}
                </span>
                <strong>{formatStageLabel(evt.stage)}</strong>
                <span>{evt.note}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
