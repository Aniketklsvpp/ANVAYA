import { useMemo, useState } from "react";
import type { EscalationAlert } from "../types/supervisor";
import { formatShortId, formatTimestampLabel } from "../utils/formatters";
import { IconAlertTriangle, IconCheckCircle, IconClock } from "./ui/Icons";
import { EmptyState, StatusBadge } from "./ui/UiPrimitives";

type EscalationAction = "CLAIM" | "RESOLVE";
type EscalationFilter = "all" | "pending" | "resolved";

interface EscalationCentreProps {
  escalations: readonly EscalationAlert[];
  pendingCount: number;
  pendingActions: ReadonlyMap<string, EscalationAction>;
  onAcknowledge: (escalationId: string) => void;
  onResolve: (escalationId: string, notes?: string) => void;
  onRequestTransfer?: (escalationId: string, destinationType: string, notes?: string) => void;
}

const STATUS_WEIGHT: Record<EscalationAlert["status"], number> = {
  OPEN: 0,
  CLAIMED: 1,
  RESOLVED: 2,
  CLOSED: 3,
};

function severityWeight(sev: string): number {
  const s = sev.toUpperCase();
  if (s.includes("CRITICAL")) return 0;
  if (s.includes("URGENT") || s.includes("HIGH")) return 1;
  return 2;
}

export function EscalationCentre({
  escalations,
  pendingCount,
  pendingActions,
  onAcknowledge,
  onResolve,
  onRequestTransfer,
}: EscalationCentreProps) {
  const [filter, setFilter] = useState<EscalationFilter>("all");
  const [notesById, setNotesById] = useState<Record<string, string>>({});

  const sortedAndFiltered = useMemo(() => {
    const filtered = escalations.filter((esc) => {
      if (filter === "pending") return esc.status === "OPEN" || esc.status === "CLAIMED";
      if (filter === "resolved") return esc.status === "RESOLVED" || esc.status === "CLOSED";
      return true;
    });
    return [...filtered].sort((a, b) => {
      const sw = STATUS_WEIGHT[a.status] - STATUS_WEIGHT[b.status];
      if (sw !== 0) return sw;
      return severityWeight(a.urgencyClassification) - severityWeight(b.urgencyClassification);
    });
  }, [escalations, filter]);

  return (
    <section className="panel" aria-label="Escalation Centre">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">
            <IconAlertTriangle size={16} />
            Escalation Centre
          </h2>
          <p className="panel-subtitle">
            Prioritized by urgency and handoff status. Critical safety escalations require explicit human review.
          </p>
        </div>
        <StatusBadge
          tone={pendingCount > 0 ? "danger" : "ok"}
          icon={pendingCount > 0 ? <IconAlertTriangle size={12} /> : <IconCheckCircle size={12} />}
        >
          {pendingCount} Pending
        </StatusBadge>
      </div>

      {escalations.length > 0 && (
        <div className="toolbar-row">
          <div className="filter-pills" role="group" aria-label="Filter escalations">
            {(["all", "pending", "resolved"] as const).map((key) => (
              <button
                key={key}
                type="button"
                className={`filter-pill ${filter === key ? "active" : ""}`}
                onClick={() => setFilter(key)}
              >
                {key === "all"
                  ? `All (${escalations.length})`
                  : key === "pending"
                    ? `Active (${escalations.filter((e) => e.status === "OPEN" || e.status === "CLAIMED").length})`
                    : `Resolved (${escalations.filter((e) => e.status === "RESOLVED" || e.status === "CLOSED").length})`}
              </button>
            ))}
          </div>
        </div>
      )}

      {escalations.length === 0 ? (
        <EmptyState
          icon={<IconCheckCircle size={22} />}
          title="No active escalations."
          description="Emergency red-flag detections and human-help requests will appear here immediately."
        />
      ) : sortedAndFiltered.length === 0 ? (
        <EmptyState
          icon={<IconCheckCircle size={20} />}
          title="No escalations match this filter."
          action={
            <button type="button" className="btn" onClick={() => setFilter("all")}>
              Show all escalations
            </button>
          }
        />
      ) : (
        <div className="escalation-list">
          {sortedAndFiltered.map((esc) => {
            const isOpen = esc.status === "OPEN";
            const isClaimed = esc.status === "CLAIMED";
            const cardCls = isOpen
              ? "escalation-card escalation-card-open"
              : isClaimed
                ? "escalation-card escalation-card-claimed"
                : "escalation-card";

            return (
              <div key={esc.id} className={cardCls}>
                <div className="escalation-card-top">
                  <div>
                    <strong className="mono" title={esc.id}>
                      {formatShortId(esc.id)}
                    </strong>{" "}
                    <span className="mono muted-text" title={`${esc.callRef} · ${esc.createdAt}`}>
                      ({formatShortId(esc.callRef)} · {formatTimestampLabel(esc.createdAt)})
                    </span>
                  </div>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <StatusBadge
                      tone={isOpen ? "danger" : isClaimed ? "warn" : "neutral"}
                      icon={
                        isOpen ? (
                          <IconAlertTriangle size={12} />
                        ) : isClaimed ? (
                          <IconClock size={12} />
                        ) : (
                          <IconCheckCircle size={12} />
                        )
                      }
                    >
                      {esc.urgencyClassification}
                    </StatusBadge>
                  </div>
                </div>

                <div style={{ fontSize: 13, marginBottom: 6 }}>
                  <strong>Reason:</strong> {esc.reason}
                </div>
                <div style={{ fontSize: 13, marginBottom: 6 }}>
                  <strong>Summary:</strong> {esc.callSummary}
                </div>
                <div className="escalation-meta">
                  <strong>Verified Patient:</strong> {esc.verifiedPatientInfo ?? "Not verified"} ·{" "}
                  <strong>Handoff Status:</strong> {esc.status} ·{" "}
                  <strong>Assigned Staff:</strong> {esc.assignedStaff ?? "Unassigned"}
                  {esc.transferState && (
                    <>
                      {" "}
                      · <strong>Transfer:</strong> {esc.transferState}
                      {esc.transferDestinationType ? ` (${esc.transferDestinationType})` : ""}
                    </>
                  )}
                </div>
                {esc.transferFailureReason && (
                  <div style={{ fontSize: 12, color: "var(--danger, #b91c1c)", marginTop: 4 }}>
                    <strong>Transfer Fallback Reason:</strong> {esc.transferFailureReason}
                  </div>
                )}
                <div style={{ fontSize: 12 }}>
                  <strong>Completed Actions:</strong>{" "}
                  {esc.completedActions.length > 0 ? esc.completedActions.join(" | ") : "None"}
                </div>

                {(isOpen || isClaimed) && (
                  <>
                    <div className="escalation-notes-row">
                      <input
                        type="text"
                        className="input-compact"
                        aria-label={`Resolution notes for ${esc.id}`}
                        placeholder="Optional handoff or resolution notes…"
                        value={notesById[esc.id] ?? ""}
                        disabled={pendingActions.has(esc.id)}
                        onChange={(e) =>
                          setNotesById((prev) => ({ ...prev, [esc.id]: e.target.value }))
                        }
                      />
                    </div>
                    <div className="escalation-actions">
                      {isOpen && (
                        <button
                          type="button"
                          className="btn btn-primary"
                          disabled={pendingActions.has(esc.id)}
                          onClick={() => onAcknowledge(esc.id)}
                        >
                          {pendingActions.get(esc.id) === "CLAIM"
                            ? "Claiming…"
                            : "Acknowledge & Assign to Me"}
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn"
                        disabled={pendingActions.has(esc.id)}
                        onClick={() => onResolve(esc.id, notesById[esc.id]?.trim() || undefined)}
                      >
                        {pendingActions.get(esc.id) === "RESOLVE"
                          ? "Resolving…"
                          : "Resolve Escalation"}
                      </button>
                      {onRequestTransfer && (
                        <button
                          type="button"
                          className="btn"
                          disabled={pendingActions.has(esc.id)}
                          onClick={() =>
                            onRequestTransfer(
                              esc.id,
                              esc.urgencyClassification.toUpperCase().includes("CRITICAL")
                                ? "EMERGENCY_DESK"
                                : "RECEPTION_DESK",
                              notesById[esc.id]?.trim() || undefined,
                            )
                          }
                        >
                          Request Desk Transfer
                        </button>
                      )}
                    </div>
                  </>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
