import type { EscalationAlert } from "../types/supervisor";

interface EscalationCentreProps {
  escalations: readonly EscalationAlert[];
  onAcknowledge: (escalationId: string) => void;
  onResolve: (escalationId: string) => void;
}

export function EscalationCentre({
  escalations,
  onAcknowledge,
  onResolve,
}: EscalationCentreProps) {
  return (
    <section className="panel" aria-label="Escalation Centre">
      <div className="panel-header">
        <h2 className="panel-title">Escalation Centre</h2>
        <span className="badge badge-danger">
          {escalations.filter((e) => e.handoffStatus === "queued").length} Pending
        </span>
      </div>

      {escalations.length === 0 ? (
        <div className="empty-state">No active escalations.</div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {escalations.map((esc) => (
            <div
              key={esc.id}
              style={{
                border: "1px solid #fca5a5",
                background: "#fffbfb",
                borderRadius: 8,
                padding: 14,
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: 8,
                }}
              >
                <div>
                  <strong className="mono">{esc.id}</strong>{" "}
                  <span className="mono" style={{ color: "var(--text-muted)" }}>
                    ({esc.callRef} · {esc.createdAt})
                  </span>
                </div>
                <span className="badge badge-danger">{esc.urgencyClassification}</span>
              </div>

              <div style={{ fontSize: 13, marginBottom: 6 }}>
                <strong>Reason:</strong> {esc.reason}
              </div>
              <div style={{ fontSize: 13, marginBottom: 6 }}>
                <strong>Summary:</strong> {esc.callSummary}
              </div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)", marginBottom: 8 }}>
                <strong>Verified Patient:</strong>{" "}
                {esc.verifiedPatientInfo ?? "Not verified"} ·{" "}
                <strong>Handoff Status:</strong> {esc.handoffStatus} ·{" "}
                <strong>Assigned Staff:</strong> {esc.assignedStaff ?? "Unassigned"}
              </div>
              <div style={{ fontSize: 12, marginBottom: 10 }}>
                <strong>Completed Actions:</strong>{" "}
                {esc.completedActions.length > 0
                  ? esc.completedActions.join(" | ")
                  : "None"}
              </div>

              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={esc.handoffStatus !== "queued"}
                  onClick={() => onAcknowledge(esc.id)}
                >
                  {esc.handoffStatus === "queued"
                    ? "Acknowledge & Assign to Me"
                    : `Acknowledged (${esc.assignedStaff ?? "Staff"})`}
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={esc.handoffStatus === "transferred"}
                  onClick={() => onResolve(esc.id)}
                >
                  {esc.handoffStatus === "transferred" ? "Resolved" : "Resolve Escalation"}
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

