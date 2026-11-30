import { useEffect, useMemo, useState } from "react";
import { MockSupervisorAdapter } from "./api/mockAdapter";
import { AnalyticsPanel } from "./components/AnalyticsPanel";
import { AuditHistoryPanel } from "./components/AuditHistoryPanel";
import { CallDetailsPanel } from "./components/CallDetailsPanel";
import { EscalationCentre } from "./components/EscalationCentre";
import { LiveCallsTable } from "./components/LiveCallsTable";
import { OverviewBar } from "./components/OverviewBar";
import { PatientJourneyPanel } from "./components/PatientJourneyPanel";
import type {
  AuditLogEntry,
  CallSessionRecord,
  ConnectionState,
  EscalationAlert,
} from "./types/supervisor";
import { computeDashboardMetrics } from "./utils/metrics";

type TabId = "operations" | "escalations" | "audit" | "analytics";

export function App() {
  const adapter = useMemo(() => new MockSupervisorAdapter(), []);

  const [tab, setTab] = useState<TabId>("operations");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [connectionState, setConnectionState] = useState<ConnectionState>("demo_mock");
  const [isDemoData, setIsDemoData] = useState(true);
  const [calls, setCalls] = useState<CallSessionRecord[]>([]);
  const [escalations, setEscalations] = useState<EscalationAlert[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [selectedCallRef, setSelectedCallRef] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    adapter
      .fetchSnapshot()
      .then((snap) => {
        if (!active) return;
        setIsDemoData(snap.isDemoData);
        setCalls(snap.calls);
        setEscalations(snap.escalations);
        setAuditLogs(snap.auditLogs);
        setSelectedCallRef(snap.calls[0]?.callRef ?? null);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load dashboard data");
        setLoading(false);
      });

    const disconnect = adapter.connect(
      (evt) => {
        if (evt.type === "call_updated") {
          setCalls((prev) =>
            prev.map((c) => (c.callRef === evt.call.callRef ? evt.call : c)),
          );
        } else if (evt.type === "escalation_created") {
          setEscalations((prev) => [evt.alert, ...prev]);
        } else if (evt.type === "audit_appended") {
          setAuditLogs((prev) => [evt.entry, ...prev]);
        }
      },
      (state) => setConnectionState(state),
    );

    return () => {
      active = false;
      disconnect();
    };
  }, [adapter]);

  const metrics = useMemo(
    () => computeDashboardMetrics(calls, escalations),
    [calls, escalations],
  );

  const selectedCall = useMemo(
    () => calls.find((c) => c.callRef === selectedCallRef) ?? null,
    [calls, selectedCallRef],
  );

  async function handleAcknowledge(escalationId: string) {
    await adapter.acknowledgeEscalation(escalationId, "Supervisor On-Duty");
    const snap = await adapter.fetchSnapshot();
    setEscalations(snap.escalations);
    setAuditLogs(snap.auditLogs);
  }

  return (
    <div>
      <header className="topbar">
        <div className="brand">
          <h1>ANVAYA</h1>
          <span>Hospital Operations Supervisor Console</span>
        </div>
        <div className="topbar-meta">
          <span className="badge badge-warn">
            Stream: {connectionState.replace(/_/g, " ")}
          </span>
        </div>
      </header>

      {isDemoData && (
        <div className="demo-banner" role="status">
          DEMO DATA MODE: Displaying explicit mock records via MockSupervisorAdapter.
          Live backend integration is pending Person 1&apos;s OpenAPI contract (contracts/openapi.yaml).
        </div>
      )}

      <nav className="nav-tabs" aria-label="Dashboard Sections">
        <button
          type="button"
          className={`nav-tab ${tab === "operations" ? "active" : ""}`}
          onClick={() => setTab("operations")}
        >
          Live Operations
        </button>
        <button
          type="button"
          className={`nav-tab ${tab === "escalations" ? "active" : ""}`}
          onClick={() => setTab("escalations")}
        >
          Escalation Centre ({metrics.pendingEscalations})
        </button>
        <button
          type="button"
          className={`nav-tab ${tab === "audit" ? "active" : ""}`}
          onClick={() => setTab("audit")}
        >
          Audit History ({auditLogs.length})
        </button>
        <button
          type="button"
          className={`nav-tab ${tab === "analytics" ? "active" : ""}`}
          onClick={() => setTab("analytics")}
        >
          Analytics
        </button>
      </nav>

      <main className="main-container">
        {loading ? (
          <div className="panel empty-state">Loading supervisor console…</div>
        ) : error ? (
          <div className="panel empty-state">Error: {error}</div>
        ) : (
          <>
            <OverviewBar metrics={metrics} isDemoData={isDemoData} />

            {tab === "operations" && (
              <>
                <div className="split-grid">
                  <LiveCallsTable
                    calls={calls}
                    selectedCallRef={selectedCallRef}
                    onSelectCall={setSelectedCallRef}
                  />
                  <CallDetailsPanel call={selectedCall} />
                </div>
                <PatientJourneyPanel call={selectedCall} />
              </>
            )}

            {tab === "escalations" && (
              <EscalationCentre
                escalations={escalations}
                onAcknowledge={handleAcknowledge}
              />
            )}

            {tab === "audit" && <AuditHistoryPanel logs={auditLogs} />}

            {tab === "analytics" && (
              <AnalyticsPanel
                metrics={metrics}
                escalationCount={escalations.length}
                isDemoData={isDemoData}
              />
            )}
          </>
        )}
      </main>
    </div>
  );
}

