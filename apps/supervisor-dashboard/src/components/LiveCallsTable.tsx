import { useMemo, useState, type KeyboardEvent } from "react";
import { MOTION_CONFIG } from "../motion/timing";
import type { CallSessionRecord } from "../types/supervisor";
import { useEntranceActive } from "./Splash";
import { formatShortId, formatStageLabel, formatTimestampLabel } from "../utils/formatters";
import { formatDuration } from "../utils/metrics";
import {
  IconActivity,
  IconAlertTriangle,
  IconCheckCircle,
  IconClock,
  IconPhone,
  IconShieldCheck,
} from "./ui/Icons";
import { EmptyState, StatusBadge, type StatusTone } from "./ui/UiPrimitives";

interface LiveCallsTableProps {
  calls: readonly CallSessionRecord[];
  selectedCallRef: string | null;
  onSelectCall: (callRef: string) => void;
}

type StatusFilter = "all" | CallSessionRecord["callStatus"];

function statusTone(status: CallSessionRecord["callStatus"]): StatusTone {
  if (status === "active") return "ok";
  if (status === "escalated") return "danger";
  if (status === "transferred") return "info";
  if (status === "completed") return "neutral";
  return "warn";
}

function statusIcon(status: CallSessionRecord["callStatus"]) {
  if (status === "active") return <IconActivity size={12} />;
  if (status === "escalated") return <IconAlertTriangle size={12} />;
  if (status === "transferred") return <IconPhone size={12} />;
  if (status === "completed") return <IconCheckCircle size={12} />;
  return <IconClock size={12} />;
}

export function LiveCallsTable({
  calls,
  selectedCallRef,
  onSelectCall,
}: LiveCallsTableProps) {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [query, setQuery] = useState("");
  const entranceActive = useEntranceActive();

  const visibleCalls = useMemo(() => {
    const q = query.trim().toLowerCase();
    return calls.filter((call) => {
      if (statusFilter !== "all" && call.callStatus !== statusFilter) {
        return false;
      }
      if (!q) return true;
      return (
        call.callRef.toLowerCase().includes(q) ||
        call.language.toLowerCase().includes(q) ||
        call.currentOperation.toLowerCase().includes(q) ||
        call.currentJourneyStage.toLowerCase().includes(q)
      );
    });
  }, [calls, statusFilter, query]);

  function handleRowKeyDown(e: KeyboardEvent<HTMLTableRowElement>, callRef: string) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onSelectCall(callRef);
    }
  }

  return (
    <section className="panel" aria-label="Live Call Monitoring">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Live Call Monitoring</h2>
          <p className="panel-subtitle">Select a row to inspect call details and patient journey.</p>
        </div>
        {calls.length > 0 && (
          <div className="toolbar-compact">
            <select
              className="select-compact"
              aria-label="Filter calls by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as StatusFilter)}
            >
              {(["all", "active", "escalated", "transferred", "completed", "disconnected"] as const).map(
                (statusKey) => (
                  <option key={statusKey} value={statusKey}>
                    {statusKey === "all"
                      ? `All (${calls.length})`
                      : `${statusKey.charAt(0).toUpperCase()}${statusKey.slice(1)} (${
                          calls.filter((c) => c.callStatus === statusKey).length
                        })`}
                  </option>
                ),
              )}
            </select>
            <input
              type="search"
              className="input-compact input-search-minimal"
              aria-label="Search live calls"
              placeholder="Search calls…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
        )}
      </div>

      {calls.length === 0 ? (
        <div className="empty-state">No call sessions recorded yet.</div>
      ) : visibleCalls.length === 0 ? (
        <EmptyState
          icon={<IconPhone size={20} />}
          title="No call sessions match the current filter."
          action={
            <button
              type="button"
              className="btn"
              onClick={() => {
                setStatusFilter("all");
                setQuery("");
              }}
            >
              Reset filter
            </button>
          }
        />
      ) : (
        <div className="table-shell">
          <div className="table-scroll">
            <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Call Reference</th>
                <th scope="col">Location</th>
                <th scope="col">Time</th>
                <th scope="col">Journey / Activity</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {visibleCalls.map((call, idx) => {
                const isSelected = call.callRef === selectedCallRef;
                const rowDelayMs =
                  MOTION_CONFIG.liveCallsDelayMs + 80 + idx * MOTION_CONFIG.rowStaggerMs;
                return (
                  <tr
                    key={call.callRef}
                    tabIndex={0}
                    aria-selected={isSelected}
                    className={`clickable ${isSelected ? "selected" : ""} ${
                      call.callStatus === "escalated" ? "escalated" : ""
                    } ${entranceActive ? "entrance-table-row" : ""}`.trim()}
                    style={entranceActive ? { animationDelay: `${rowDelayMs}ms` } : undefined}
                    onClick={() => onSelectCall(call.callRef)}
                    onKeyDown={(e) => handleRowKeyDown(e, call.callRef)}
                  >
                    <td className="call-ref-cell">
                      <div className="mono call-ref-id" title={call.callRef}>
                        {formatShortId(call.callRef)}
                      </div>
                      <div className="call-ref-meta">
                        <span>{call.language.toUpperCase()}</span>
                        <span aria-hidden="true">·</span>
                        <span className={call.patientVerified ? "verified" : ""}>
                          {call.patientVerified && <IconShieldCheck size={10} />}
                          {call.patientVerified ? "Verified" : "Unverified"}
                        </span>
                      </div>
                    </td>
                    <td
                      className="call-campus-cell"
                      title={`${call.hospitalName} — ${call.branchName}`}
                    >
                      <div className="call-campus-name">{formatShortId(call.branchName)}</div>
                    </td>
                    <td className="mono call-time-cell">
                      <div title={call.startTime}>{formatTimestampLabel(call.startTime)}</div>
                      <div className="muted-text">{formatDuration(call.durationSeconds)}</div>
                    </td>
                    <td className="call-op-cell">
                      <div className="call-op-title">{call.currentOperation}</div>
                      <div className="muted-text">
                        {formatStageLabel(call.currentJourneyStage)}
                      </div>
                    </td>
                    <td className="call-status-cell">
                      <StatusBadge tone={statusTone(call.callStatus)} icon={statusIcon(call.callStatus)}>
                        {call.callStatus}
                      </StatusBadge>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          </div>
        </div>
      )}
    </section>
  );
}
