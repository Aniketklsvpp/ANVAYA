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

  const infoEntries = Object.entries(call.extractedInfo);
  const prepEntry = infoEntries.find(([k]) => k.toLowerCase().includes("prep"));
  const primaryEntries = infoEntries.filter(([k]) => !k.toLowerCase().includes("prep"));

  return (
    <section className="panel" aria-label="Call Details">
      <div key={call.callRef} className="call-details-swap">
      <div className="panel-header">
        <div>
          <h2 className="panel-title mono" title={call.callRef}>
            {formatShortId(call.callRef)}
          </h2>
          <p className="panel-subtitle">
            {formatTimestampLabel(call.startTime)} · {formatDuration(call.durationSeconds)}
          </p>
        </div>
        <div className="call-details-badges">
          <StatusBadge
            tone={
              call.callStatus === "escalated"
                ? "danger"
                : call.callStatus === "active"
                  ? "ok"
                  : "neutral"
            }
          >
            {call.callStatus}
          </StatusBadge>
          <span className="call-meta-chip">{call.language}</span>
          <StatusBadge
            tone={call.patientVerified ? "ok" : "warn"}
            icon={call.patientVerified ? <IconShieldCheck size={11} /> : <IconClock size={11} />}
            preserveCase
          >
            {call.patientVerified ? "Verified" : "Unverified"}
          </StatusBadge>
        </div>
      </div>

      <dl className="kv-grid kv-subcards">
        <div className="kv-subcard">
          <dt className="kv-subcard-label">Call Status</dt>
          <dd className="kv-subcard-val">{call.callStatus.toUpperCase()}</dd>
        </div>
        <div className="kv-subcard">
          <dt className="kv-subcard-label">Booking Outcome</dt>
          <dd className="kv-subcard-val">
            {call.bookingCompleted ? "Confirmed" : "Pending"}
          </dd>
        </div>
        {primaryEntries.map(([k, v]) => {
          const formattedLabel = k
            .replace(/([a-z])([A-Z])/g, "$1 $2")
            .replace(/_/g, " ");
          const isWide = k.toLowerCase() === "preferredwindow" || k === "preferred_window";
          return (
            <div key={k} className={`kv-subcard ${isWide ? "kv-subcard-wide" : ""}`.trim()}>
              <dt className="kv-subcard-label">{formattedLabel}</dt>
              <dd className="kv-subcard-val" title={v}>
                {formatShortId(v)}
              </dd>
            </div>
          );
        })}
      </dl>

      {prepEntry && (
        <div className="call-prep-callout">
          <div className="call-prep-callout-label">PREPARATION NOTE</div>
          <p className="call-prep-callout-text">{prepEntry[1]}</p>
        </div>
      )}

      <div className="panel-section-divider">
        <div className="kpi-label" style={{ marginBottom: 10 }}>
          Conversation Transcript
        </div>
        <div className="transcript-list">
          {call.transcript.length === 0 ? (
            <div className="empty-state">
              No conversation transcript stored by the backend for this call.
            </div>
          ) : (
            call.transcript.map((item) => {
              const isCaller = item.speaker.toLowerCase() === "caller";
              return (
                <div
                  key={item.id}
                  className={`transcript-item ${isCaller ? "transcript-item-caller" : "transcript-item-agent"}`}
                >
                  <div className="transcript-meta">
                    <strong className="transcript-speaker">{item.speaker.toUpperCase()}</strong>
                    <span className="mono muted-text tabular-nums">
                      {formatTimestampLabel(item.timestamp)}
                    </span>
                  </div>
                  <div className="transcript-text">{item.text}</div>
                </div>
              );
            })
          )}
        </div>
      </div>

      <details className="details-collapsible details-inset-bar">
        <summary className="details-collapsible-summary">
          <span>Tool Calls &amp; Audit History</span>
          <span className="mono muted-text tabular-nums">{call.toolCalls.length} events</span>
        </summary>
        <div className="details-collapsible-body">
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
        </div>
      </details>
      </div>
    </section>
  );
}
