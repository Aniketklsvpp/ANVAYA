import { useEffect, useMemo, useState } from "react";
import type { RealtimeEventClient, SupervisorApiClient } from "./api/client";
import { LiveSupervisorAdapter } from "./api/liveAdapter";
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
  ContractRealtimeEvent,
  EscalationAlert,
} from "./types/supervisor";
import { computeDashboardMetrics } from "./utils/metrics";

type TabId = "operations" | "escalations" | "audit" | "analytics";

function createAdapter(): {
  api: SupervisorApiClient;
  realtime: RealtimeEventClient;
  modeError: string | null;
} {
  const mode = (import.meta.env.VITE_ANVAYA_DASHBOARD_MODE ?? "demo_mock").toLowerCase();
  if (mode === "live") {
    try {
      const live = new LiveSupervisorAdapter({
        baseUrl: import.meta.env.VITE_ANVAYA_API_BASE_URL ?? "",
        token: import.meta.env.VITE_ANVAYA_SUPERVISOR_JWT ?? "",
        hospitalId: import.meta.env.VITE_ANVAYA_HOSPITAL_ID ?? "",
        branchId: import.meta.env.VITE_ANVAYA_BRANCH_ID || undefined,
      });
      return { api: live, realtime: live, modeError: null };
    } catch (err: unknown) {
      const mock = new MockSupervisorAdapter();
      return {
        api: mock,
        realtime: mock,
        modeError:
          err instanceof Error
            ? err.message
            : "Live backend configuration is incomplete.",
      };
    }
  }
  const mock = new MockSupervisorAdapter();
  return { api: mock, realtime: mock, modeError: null };
}

function connectionBadgeClass(state: ConnectionState): string {
  if (state === "connected") return "badge badge-ok";
  if (state === "auth_failed" || state === "error") return "badge badge-danger";
  return "badge badge-warn";
}

export function App() {
  const { api, realtime, modeError } = useMemo(() => createAdapter(), []);

  const [tab, setTab] = useState<TabId>("operations");
  const [loading, setLoading] = useState(!modeError);
  const [error, setError] = useState<string | null>(modeError);
  const [actionError, setActionError] = useState<string | null>(null);
  const [connectionState, setConnectionState] = useState<ConnectionState>(
    modeError ? "error" : api.isDemoAdapter ? "demo_mock" : "connecting",
  );
  const [isDemoData, setIsDemoData] = useState(api.isDemoAdapter && !modeError);
  const [calls, setCalls] = useState<CallSessionRecord[]>([]);
  const [escalations, setEscalations] = useState<EscalationAlert[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [selectedCallRef, setSelectedCallRef] = useState<string | null>(null);

  useEffect(() => {
    if (modeError) return;
    let active = true;

    api
      .fetchSnapshot()
      .then((snap) => {
        if (!active) return;
        setIsDemoData(snap.isDemoData);
        setCalls((prev) => {
          const seen = new Set(snap.calls.map((c) => c.callRef));
          const extra = prev.filter((c) => !seen.has(c.callRef));
          return [...extra, ...snap.calls];
        });
        setEscalations((prev) => {
          const seen = new Set(snap.escalations.map((e) => e.id));
          const extra = prev.filter((e) => !seen.has(e.id));
          return [...extra, ...snap.escalations];
        });
        setAuditLogs((prev) => {
          const seen = new Set(snap.auditLogs.map((a) => a.id));
          const extra = prev.filter((a) => !seen.has(a.id));
          return [...extra, ...snap.auditLogs];
        });
        setSelectedCallRef((prev) => prev ?? snap.calls[0]?.callRef ?? null);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load backend snapshot");
        setLoading(false);
      });

    const disconnect = realtime.connect(
      (evt) => {
        if (evt.type === "call_updated") {
          setCalls((prev) =>
            prev.map((c) => (c.callRef === evt.call.callRef ? evt.call : c)),
          );
        } else if (evt.type === "escalation_created") {
          setEscalations((prev) => [evt.alert, ...prev]);
        } else if (evt.type === "audit_appended") {
          setAuditLogs((prev) => [evt.entry, ...prev]);
        } else if (evt.type === "contract_event") {
          applyContractEvent(evt.event);
        }
      },
      (state) => setConnectionState(state),
    );

    return () => {
      active = false;
      disconnect();
    };
  }, [api, realtime, modeError]);

  function applyContractEvent(evt: ContractRealtimeEvent) {
    const callId = typeof evt.payload.call_id === "string" ? evt.payload.call_id : null;
    if (evt.event_type === "call.started" && callId) {
      setCalls((prev) => {
        if (prev.some((c) => c.callRef === callId)) {
          return prev;
        }
        return [
          {
            callRef: callId,
            hospitalName: evt.hospital_id,
            branchName: evt.branch_id ?? "Primary",
            startTime: evt.occurred_at,
            durationSeconds: 0,
            language: "en",
            conversationStatus: "ACTIVE",
            currentJourneyStage: "identification",
            currentOperation: "CALL_STARTED",
            callStatus: "active",
            patientVerified: false,
            responseLatencyMs: null,
            extractedInfo: {},
            journeyHistory: [],
            transcript: [],
            toolCalls: [],
            bookingCompleted: false,
          },
          ...prev,
        ];
      });
    } else if (evt.event_type === "call.ended" && callId) {
      setCalls((prev) =>
        prev.map((c) =>
          c.callRef === callId ? { ...c, callStatus: "completed", conversationStatus: "ENDED" } : c,
        ),
      );
    } else if (evt.event_type === "journey.transitioned" && callId) {
      const toState =
        typeof evt.payload.to_state === "string" ? evt.payload.to_state : "UPDATED";
      setCalls((prev) =>
        prev.map((c) =>
          c.callRef === callId ? { ...c, currentOperation: toState } : c,
        ),
      );
    } else if (evt.event_type === "escalation.created") {
      const escId =
        typeof evt.payload.escalation_id === "string"
          ? evt.payload.escalation_id
          : evt.event_id;
      setEscalations((prev) => {
        if (prev.some((e) => e.id === escId)) {
          return prev;
        }
        return [
          {
            id: escId,
            callRef: callId ?? "UNKNOWN",
            reason:
              typeof evt.payload.reason_code === "string"
                ? evt.payload.reason_code
                : "ESCALATION",
            urgencyClassification:
              typeof evt.payload.severity === "string" ? evt.payload.severity : "HIGH",
            callSummary:
              typeof evt.payload.summary === "string"
                ? evt.payload.summary
                : "Escalation event received",
            verifiedPatientInfo: null,
            completedActions: [],
            handoffStatus: "queued",
            assignedStaff: null,
            createdAt: evt.occurred_at,
          },
          ...prev,
        ];
      });
    } else if (evt.event_type === "escalation.resolved") {
      const escId =
        typeof evt.payload.escalation_id === "string" ? evt.payload.escalation_id : "";
      setEscalations((prev) =>
        prev.map((e) =>
          e.id === escId ? { ...e, handoffStatus: "transferred" } : e,
        ),
      );
    } else if (
      (evt.event_type === "appointment.booked" ||
        evt.event_type === "appointment.rescheduled" ||
        evt.event_type === "appointment.cancelled") &&
      callId
    ) {
      setCalls((prev) =>
        prev.map((c) =>
          c.callRef === callId
            ? {
                ...c,
                bookingCompleted: evt.event_type === "appointment.booked",
                currentOperation: evt.event_type,
              }
            : c,
        ),
      );
    }

    setAuditLogs((prev) => [
      {
        id: evt.event_id || `EVT-${Date.now()}`,
        timestamp: evt.occurred_at,
        callRef: callId ?? "SYSTEM",
        category:
          evt.event_type === "safety.flagged"
            ? "safety_trigger"
            : evt.event_type.startsWith("escalation.")
              ? "escalation"
              : "tool_action",
        actor: "backend_tool",
        outcome: evt.event_type === "safety.flagged" ? "escalated" : "success",
        summary: `SSE event: ${evt.event_type}`,
      },
      ...prev,
    ]);
  }

  const metrics = useMemo(
    () => computeDashboardMetrics(calls, escalations, isDemoData),
    [calls, escalations, isDemoData],
  );

  const selectedCall = useMemo(
    () => calls.find((c) => c.callRef === selectedCallRef) ?? null,
    [calls, selectedCallRef],
  );

  async function handleAcknowledge(escalationId: string) {
    setActionError(null);
    try {
      await api.acknowledgeEscalation(escalationId, "Supervisor On-Duty");
      const snap = await api.fetchSnapshot();
      setEscalations(snap.escalations);
      setAuditLogs(snap.auditLogs);
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to acknowledge escalation");
    }
  }

  async function handleResolve(escalationId: string) {
    setActionError(null);
    try {
      await api.resolveEscalation(
        escalationId,
        "Supervisor On-Duty",
        "Handled and routed via Supervisor Console",
      );
      const snap = await api.fetchSnapshot();
      setEscalations(snap.escalations);
      setAuditLogs(snap.auditLogs);
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : "Failed to resolve escalation");
    }
  }

  return (
    <div>
      <header className="topbar">
        <div className="brand">
          <h1>ANVAYA</h1>
          <span>Hospital Operations Supervisor Console</span>
        </div>
        <div className="topbar-meta">
          <span className={connectionBadgeClass(connectionState)}>
            {isDemoData ? "DEMO MODE" : "LIVE"} · {connectionState.replace(/_/g, " ")}
          </span>
        </div>
      </header>

      {isDemoData && (
        <div className="demo-banner" role="status">
          DEMO DATA MODE: Displaying explicit mock records via MockSupervisorAdapter.
          Set VITE_ANVAYA_DASHBOARD_MODE=live once Person 1&apos;s FastAPI backend is running.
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
          <div className="panel empty-state" role="alert">
            <strong>Backend Connection Error:</strong> {error}
          </div>
        ) : (
          <>
            {actionError && (
              <div className="demo-banner" role="alert" style={{ marginBottom: 12 }}>
                <strong>Action Error:</strong> {actionError}
              </div>
            )}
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
                onResolve={handleResolve}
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
