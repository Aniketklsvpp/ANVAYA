import { JOURNEY_STAGE_ORDER, type CallSessionRecord } from "../types/supervisor";

interface PatientJourneyPanelProps {
  call: CallSessionRecord | null;
}

export function PatientJourneyPanel({ call }: PatientJourneyPanelProps) {
  if (!call) {
    return (
      <section className="panel" aria-label="Patient Journey">
        <h2 className="panel-title">Patient Journey</h2>
        <div className="empty-state">Select a call to inspect its patient journey.</div>
      </section>
    );
  }

  const visitedStages = new Set(call.journeyHistory.map((e) => e.stage));

  return (
    <section className="panel" aria-label="Patient Journey">
      <div className="panel-header">
        <h2 className="panel-title">Patient Journey — {call.callRef}</h2>
        <span className="badge badge-neutral">
          {call.patientVerified
            ? call.verifiedPatientRef ?? "Verified"
            : "Unverified Caller"}
        </span>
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

          return (
            <div key={stage} className={cls}>
              <div>{stage.replace(/_/g, " ")}</div>
            </div>
          );
        })}
      </div>

      <div style={{ marginTop: 14 }}>
        <div className="kpi-label" style={{ marginBottom: 6 }}>
          Stage History
        </div>
        {call.journeyHistory.map((evt, idx) => (
          <div
            key={`${evt.stage}-${idx}`}
            style={{
              display: "flex",
              gap: 12,
              padding: "4px 0",
              borderBottom: "1px solid #f1f5f9",
              fontSize: 12,
            }}
          >
            <span className="mono" style={{ color: "var(--text-muted)" }}>
              {evt.timestamp}
            </span>
            <strong>{evt.stage.replace(/_/g, " ")}</strong>
            <span>{evt.note}</span>
          </div>
        ))}
      </div>
    </section>
  );
}

