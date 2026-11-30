import type { CallSessionRecord } from "../types/supervisor";

interface CallDetailsPanelProps {
  call: CallSessionRecord | null;
}

export function CallDetailsPanel({ call }: CallDetailsPanelProps) {
  if (!call) {
    return (
      <section className="panel" aria-label="Call Details">
        <h2 className="panel-title">Call Details</h2>
        <div className="empty-state">Select a call session to view transcript and tool history.</div>
      </section>
    );
  }

  return (
    <section className="panel" aria-label="Call Details">
      <div className="panel-header">
        <h2 className="panel-title">Call Details — {call.callRef}</h2>
        <span className="badge badge-neutral">
          {call.patientVerified ? "Verified Access" : "Restricted (Unverified)"}
        </span>
      </div>

      <div className="kpi-label" style={{ marginBottom: 6 }}>
        Extracted Information
      </div>
      <div className="kv-grid" style={{ marginBottom: 14 }}>
        {Object.entries(call.extractedInfo).map(([k, v]) => (
          <div key={k} className="kv-box">
            <div style={{ fontSize: 11, color: "var(--text-muted)" }}>{k}</div>
            <div style={{ fontWeight: 600, fontSize: 12 }}>{v}</div>
          </div>
        ))}
      </div>

      <div className="kpi-label" style={{ marginBottom: 6 }}>
        Conversation Transcript
      </div>
      <div className="transcript-list" style={{ marginBottom: 14 }}>
        {call.transcript.map((item) => (
          <div key={item.id} className="transcript-item">
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11 }}>
              <strong>{item.speaker.toUpperCase()}</strong>
              <span className="mono" style={{ color: "var(--text-muted)" }}>
                {item.timestamp} ({item.language})
              </span>
            </div>
            <div style={{ marginTop: 4 }}>{item.text}</div>
          </div>
        ))}
      </div>

      <div className="kpi-label" style={{ marginBottom: 6 }}>
        Tool Call History
      </div>
      <table className="data-table">
        <thead>
          <tr>
            <th>Time</th>
            <th>Tool</th>
            <th>Status</th>
            <th>Latency</th>
            <th>Summary</th>
          </tr>
        </thead>
        <tbody>
          {call.toolCalls.map((tc) => (
            <tr key={tc.id}>
              <td className="mono">{tc.timestamp}</td>
              <td className="mono">{tc.toolName}</td>
              <td>
                <span
                  className={
                    tc.status === "succeeded"
                      ? "badge badge-ok"
                      : tc.status === "failed"
                        ? "badge badge-danger"
                        : "badge badge-warn"
                  }
                >
                  {tc.status}
                </span>
              </td>
              <td className="mono">{tc.latencyMs} ms</td>
              <td>{tc.errorMessage ?? tc.summary}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

