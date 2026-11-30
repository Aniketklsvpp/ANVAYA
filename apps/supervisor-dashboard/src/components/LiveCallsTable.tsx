import type { CallSessionRecord } from "../types/supervisor";
import { formatDuration } from "../utils/metrics";

interface LiveCallsTableProps {
  calls: readonly CallSessionRecord[];
  selectedCallRef: string | null;
  onSelectCall: (callRef: string) => void;
}

function statusBadgeClass(status: CallSessionRecord["callStatus"]): string {
  if (status === "active") return "badge badge-ok";
  if (status === "escalated") return "badge badge-danger";
  if (status === "completed") return "badge badge-neutral";
  return "badge badge-warn";
}

export function LiveCallsTable({
  calls,
  selectedCallRef,
  onSelectCall,
}: LiveCallsTableProps) {
  return (
    <section className="panel" aria-label="Live Call Monitoring">
      <div className="panel-header">
        <h2 className="panel-title">Live Call Monitoring</h2>
        <span className="mono">{calls.length} sessions</span>
      </div>

      {calls.length === 0 ? (
        <div className="empty-state">No call sessions recorded yet.</div>
      ) : (
        <table className="data-table">
          <thead>
            <tr>
              <th>Call Ref</th>
              <th>Hospital / Branch</th>
              <th>Start / Duration</th>
              <th>Lang</th>
              <th>Journey Stage</th>
              <th>Current Operation</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {calls.map((call) => (
              <tr
                key={call.callRef}
                className={`clickable ${
                  call.callRef === selectedCallRef ? "selected" : ""
                }`}
                onClick={() => onSelectCall(call.callRef)}
              >
                <td className="mono">{call.callRef}</td>
                <td>
                  <div>{call.hospitalName}</div>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>
                    {call.branchName}
                  </div>
                </td>
                <td className="mono">
                  <div>{call.startTime}</div>
                  <div style={{ color: "var(--text-muted)" }}>
                    {formatDuration(call.durationSeconds)}
                  </div>
                </td>
                <td>
                  <span className="badge badge-neutral">{call.language}</span>
                </td>
                <td>{call.currentJourneyStage.replace(/_/g, " ")}</td>
                <td>
                  <div>{call.currentOperation}</div>
                  <div style={{ fontSize: 11, color: "var(--text-muted)" }}>
                    {call.conversationStatus}
                  </div>
                </td>
                <td>
                  <span className={statusBadgeClass(call.callStatus)}>
                    {call.callStatus}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

