import { useState } from "react";
import type { AuditCategory, AuditLogEntry } from "../types/supervisor";
import { formatShortId, formatTimestampLabel } from "../utils/formatters";
import { IconAlertTriangle, IconCheckCircle, IconClock } from "./ui/Icons";
import { StatusBadge } from "./ui/UiPrimitives";

interface AuditHistoryPanelProps {
  logs: readonly AuditLogEntry[];
}

const CATEGORIES: readonly ("all" | AuditCategory)[] = [
  "all",
  "verification",
  "registration",
  "appointment_created",
  "appointment_rescheduled",
  "appointment_cancelled",
  "tool_action",
  "safety_trigger",
  "escalation",
  "notification",
];

export function AuditHistoryPanel({ logs }: AuditHistoryPanelProps) {
  const [filter, setFilter] = useState<"all" | AuditCategory>("all");
  const [search, setSearch] = useState("");

  const q = search.trim().toLowerCase();
  const visible = logs.filter((entry) => {
    if (filter !== "all" && entry.category !== filter) return false;
    if (!q) return true;
    return (
      entry.callRef.toLowerCase().includes(q) ||
      entry.summary.toLowerCase().includes(q) ||
      entry.actor.toLowerCase().includes(q)
    );
  });

  return (
    <section className="panel" aria-label="Audit History">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Audit History</h2>
          <p className="panel-subtitle">Chronological safety, verification, escalation, and booking events.</p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <input
            type="search"
            className="input-compact audit-search-input"
            aria-label="Search audit records"
            placeholder="Filter by call or summary…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select
            className="select-compact"
            aria-label="Filter audit category"
            value={filter}
            onChange={(e) => setFilter(e.target.value as "all" | AuditCategory)}
          >
            {CATEGORIES.map((cat) => (
              <option key={cat} value={cat}>
                {cat === "all" ? "All Categories" : cat.replace(/_/g, " ")}
              </option>
            ))}
          </select>
        </div>
      </div>

      {visible.length === 0 ? (
        <div className="empty-state">No audit records match the selected filter.</div>
      ) : (
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Time</th>
                <th scope="col">Call Ref</th>
                <th scope="col">Category</th>
                <th scope="col">Actor</th>
                <th scope="col">Outcome</th>
                <th scope="col">Summary</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((entry) => (
                <tr key={entry.id}>
                  <td className="mono" title={entry.timestamp}>
                    {formatTimestampLabel(entry.timestamp)}
                  </td>
                  <td className="mono" title={entry.callRef}>
                    {formatShortId(entry.callRef)}
                  </td>
                  <td>{entry.category.replace(/_/g, " ")}</td>
                  <td className="mono">{entry.actor}</td>
                  <td>
                    <StatusBadge
                      tone={
                        entry.outcome === "success"
                          ? "ok"
                          : entry.outcome === "escalated"
                            ? "danger"
                            : "warn"
                      }
                      icon={
                        entry.outcome === "success" ? (
                          <IconCheckCircle size={11} />
                        ) : entry.outcome === "escalated" ? (
                          <IconAlertTriangle size={11} />
                        ) : (
                          <IconClock size={11} />
                        )
                      }
                    >
                      {entry.outcome}
                    </StatusBadge>
                  </td>
                  <td>{entry.summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
