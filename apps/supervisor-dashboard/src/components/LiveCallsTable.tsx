import { useMemo, useState, type KeyboardEvent } from "react";
import type { CallSessionRecord } from "../types/supervisor";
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
          <h2 className="panel-title">
            <IconPhone size={16} />
            Live Call Monitoring
          </h2>
          <p className="panel-subtitle">Select a call row to inspect details and patient journey state.</p>
        </div>
        <span className="mono">{calls.length} sessions</span>
      </div>

      {calls.length > 0 && (
        <div className="toolbar-row">
          <div className="filter-pills" role="group" aria-label="Filter calls by status">
            {(["all", "active", "escalated", "transferred", "completed", "disconnected"] as const).map((statusKey) => (
              <button
                key={statusKey}
                type="button"
                className={`filter-pill ${statusFilter === statusKey ? "active" : ""}`}
                onClick={() => setStatusFilter(statusKey)}
              >
                {statusKey === "all"
                  ? `All (${calls.length})`
                  : `${statusKey.charAt(0).toUpperCase()}${statusKey.slice(1)} (${
                      calls.filter((c) => c.callStatus === statusKey).length
                    })`}
              </button>
            ))}
          </div>
          <input
            type="search"
            className="input-compact"
            aria-label="Search live calls"
            placeholder="Search ref, lang, stage…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      )}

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
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Call Ref</th>
                <th scope="col">Campus</th>
                <th scope="col">Start / Duration</th>
                <th scope="col">Lang &amp; Verify</th>
                <th scope="col">Journey Stage</th>
                <th scope="col">Current Operation</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {visibleCalls.map((call) => {
                const isSelected = call.callRef === selectedCallRef;
                return (
                  <tr
                    key={call.callRef}
                    tabIndex={0}
                    aria-selected={isSelected}
                    className={`clickable ${isSelected ? "selected" : ""}`}
                    onClick={() => onSelectCall(call.callRef)}
                    onKeyDown={(e) => handleRowKeyDown(e, call.callRef)}
                  >
                    <td className="mono" title={call.callRef}>
                      {formatShortId(call.callRef)}
                    </td>
                    <td>
                      <div title={call.hospitalName}>{formatShortId(call.hospitalName)}</div>
                      <div className="muted-text" title={call.branchName}>
                        {formatShortId(call.branchName)}
                      </div>
                    </td>
                    <td className="mono">
                      <div title={call.startTime}>{formatTimestampLabel(call.startTime)}</div>
                      <div className="muted-text">{formatDuration(call.durationSeconds)}</div>
                    </td>
                    <td>
                      <div style={{ display: "flex", flexDirection: "column", gap: 4, alignItems: "flex-start" }}>
                        <StatusBadge tone="neutral">{call.language}</StatusBadge>
                        <StatusBadge
                          tone={call.patientVerified ? "ok" : "neutral"}
                          icon={call.patientVerified ? <IconShieldCheck size={11} /> : undefined}
                        >
                          {call.patientVerified ? "Verified" : "Unverified"}
                        </StatusBadge>
                      </div>
                    </td>
                    <td>{formatStageLabel(call.currentJourneyStage)}</td>
                    <td>
                      <div>{call.currentOperation}</div>
                      <div className="muted-text">{call.conversationStatus}</div>
                    </td>
                    <td>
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
      )}
    </section>
  );
}
