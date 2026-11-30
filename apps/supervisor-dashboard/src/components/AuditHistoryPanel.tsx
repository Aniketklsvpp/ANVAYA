import { useState } from "react";
import type { AuditCategory, AuditLogEntry } from "../types/supervisor";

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

  const visible =
    filter === "all" ? logs : logs.filter((entry) => entry.category === filter);

  return (
    <section className="panel" aria-label="Audit History">
      <div className="panel-header">
        <h2 className="panel-title">Audit History</h2>
        <select
          aria-label="Filter audit category"
          value={filter}
          onChange={(e) => setFilter(e.target.value as "all" | AuditCategory)}
          style={{
            padding: "5px 8px",
            borderRadius: 6,
            border: "1px solid var(--border)",
            fontSize: 12,
          }}
        >
          {CATEGORIES.map((cat) => (
            <option key={cat} value={cat}>
              {cat === "all" ? "All Categories" : cat.replace(/_/g, " ")}
            </option>
          ))}
        </select>
      </div>

      {visible.length === 0 ? (
        <div className="empty-state">No audit records match the selected filter.</div>
      ) : (
        <table className="data-table">
          <thead>
            <tr>
              <th>Time</th>
              <th>Call Ref</th>
              <th>Category</th>
              <th>Actor</th>
              <th>Outcome</th>
              <th>Summary</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((entry) => (
              <tr key={entry.id}>
                <td className="mono">{entry.timestamp}</td>
                <td className="mono">{entry.callRef}</td>
                <td>{entry.category.replace(/_/g, " ")}</td>
                <td className="mono">{entry.actor}</td>
                <td>
                  <span
                    className={
                      entry.outcome === "success"
                        ? "badge badge-ok"
                        : entry.outcome === "escalated"
                          ? "badge badge-danger"
                          : "badge badge-warn"
                    }
                  >
                    {entry.outcome}
                  </span>
                </td>
                <td>{entry.summary}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

