import type { CallSessionRecord } from "../types/supervisor";
import { formatShortId, formatTimestampLabel } from "../utils/formatters";
import { formatDuration } from "../utils/metrics";
import { IconClock, IconInfo, IconShieldCheck } from "./ui/Icons";
import { EmptyState, StatusBadge } from "./ui/UiPrimitives";

interface CallDetailsPanelProps {
  call: CallSessionRecord | null;
}

export function CallDetailsPanel({ call }: CallDetailsPanelProps) {
  if (!call) {
    return (
      <section className="panel" aria-label="Call Details">
        <h2 className="panel-title">Call Details</h2>
        <EmptyState
          icon={<IconInfo size={20} />}
          title="Select a call session"
          description="Choose a row from Live Call Monitoring to view metadata, transcript, and tool history."
        />
      </section>
    );
  }

  return (
    <section className="panel" aria-label="Call Details">
      <div className="panel-header">
        <div>
          <h2 className="panel-title" title={call.callRef}>
            Call Details — {formatShortId(call.callRef)}
          </h2>
          <p className="panel-subtitle">
            Started {formatTimestampLabel(call.startTime)} · Duration {formatDuration(call.durationSeconds)}
          </p>
        </div>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          <StatusBadge tone="info" preserveCase>
            Language: {call.language}
          </StatusBadge>
          <StatusBadge
            tone={call.patientVerified ? "ok" : "warn"}
            icon={call.patientVerified ? <IconShieldCheck size={12} /> : <IconClock size={12} />}
            preserveCase
          >
            {call.patientVerified ? "Verified Access" : "Restricted (Unverified)"}
          </StatusBadge>
        </div>
      </div>

      <div className="kpi-label" style={{ marginBottom: 6 }}>
        Extracted Intake &amp; Session Metadata
      </div>
      <div className="kv-grid" style={{ marginBottom: 14 }}>
        <div className="kv-box">
          <div className="muted-text">Call Status</div>
          <div style={{ fontWeight: 600, fontSize: 12 }}>{call.callStatus.toUpperCase()}</div>
        </div>
        <div className="kv-box">
          <div className="muted-text">Booking Outcome</div>
          <div style={{ fontWeight: 600, fontSize: 12 }}>
            {call.bookingCompleted ? "Appointment Confirmed" : "No Completed Booking"}
          </div>
        </div>
        {Object.entries(call.extractedInfo).map(([k, v]) => (
          <div key={k} className="kv-box">
            <div className="muted-text">{k.replace(/_/g, " ")}</div>
            <div style={{ fontWeight: 600, fontSize: 12 }} title={v}>
              {formatShortId(v)}
            </div>
          </div>
        ))}
      </div>

      <div className="kpi-label" style={{ marginBottom: 6 }}>
        Conversation Transcript
      </div>
      <div className="transcript-list" style={{ marginBottom: 14 }}>
        {call.transcript.length === 0 ? (
          <div className="empty-state">
            No conversation transcript stored by the backend for this call.
          </div>
        ) : (
          call.transcript.map((item) => (
            <div key={item.id} className="transcript-item">
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11 }}>
                <strong>{item.speaker.toUpperCase()}</strong>
                <span className="mono muted-text">
                  {formatTimestampLabel(item.timestamp)} ({item.language})
                </span>
              </div>
              <div style={{ marginTop: 4 }}>{item.text}</div>
            </div>
          ))
        )}
      </div>

      <div className="kpi-label" style={{ marginBottom: 6 }}>
        Tool Call &amp; Audit Action History
      </div>
      {call.toolCalls.length === 0 ? (
        <div className="empty-state">No tool or action events recorded for this call yet.</div>
      ) : (
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Time</th>
                <th scope="col">Action / Tool</th>
                <th scope="col">Status</th>
                <th scope="col">Latency</th>
                <th scope="col">Summary</th>
              </tr>
            </thead>
            <tbody>
              {call.toolCalls.map((tc) => (
                <tr key={tc.id}>
                  <td className="mono" title={tc.timestamp}>
                    {formatTimestampLabel(tc.timestamp)}
                  </td>
                  <td className="mono">{tc.toolName}</td>
                  <td>
                    <StatusBadge
                      tone={
                        tc.status === "succeeded"
                          ? "ok"
                          : tc.status === "failed"
                            ? "danger"
                            : "warn"
                      }
                    >
                      {tc.status}
                    </StatusBadge>
                  </td>
                  <td className="mono">
                    {tc.latencyMs === null ? "N/A" : `${tc.latencyMs} ms`}
                  </td>
                  <td>{tc.errorMessage ?? tc.summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
