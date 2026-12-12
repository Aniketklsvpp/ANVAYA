import { FormEvent, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { RealtimeEventClient, SupervisorApiClient } from "./api/client";
import {
  applyCallContractEvent,
  BackendApiError,
  LiveSupervisorAdapter,
} from "./api/liveAdapter";
import { MockSupervisorAdapter } from "./api/mockAdapter";
import { AnalyticsPanel } from "./components/AnalyticsPanel";
import { AppointmentsPanel } from "./components/AppointmentsPanel";
import { AuditHistoryPanel } from "./components/AuditHistoryPanel";
import { CallDetailsPanel } from "./components/CallDetailsPanel";
import { EscalationCentre } from "./components/EscalationCentre";
import { IntegrationsPanel } from "./components/IntegrationsPanel";
import { KnowledgePanel } from "./components/KnowledgePanel";
import { LiveCallsTable } from "./components/LiveCallsTable";
import { OverviewBar } from "./components/OverviewBar";
import { PatientJourneyPanel } from "./components/PatientJourneyPanel";
import {
  IconActivity,
  IconAlertTriangle,
  IconClock,
  IconRefreshCw,
} from "./components/ui/Icons";
import {
  AlertBanner,
  AppHeader,
  SkeletonPanel,
  StatusBadge,
  ToastList,
  type StatusTone,
  type ToastMessage,
} from "./components/ui/UiPrimitives";
import type {
  AuditLogEntry,
  CallSessionRecord,
  ConnectionState,
  ContractRealtimeEvent,
  EscalationAlert,
  SupervisorSnapshot,
} from "./types/supervisor";
import { computeDashboardMetrics } from "./utils/metrics";
import { isInternalSimulatorEnabled } from "./internalSimulator";

type TabId =
  | "operations"
  | "escalations"
  | "appointments"
  | "knowledge"
  | "integrations"
  | "audit"
  | "analytics";
type EscalationAction = "CLAIM" | "RESOLVE";

function isEscalationStatus(value: unknown): value is EscalationAlert["status"] {
  return (
    value === "OPEN" ||
    value === "CLAIMED" ||
    value === "RESOLVED" ||
    value === "CLOSED"
  );
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

const SESSION_TOKEN_STORAGE_KEY = "anvaya_supervisor_jwt";

function readInitialSupervisorToken(): { token: string; fromSessionStorage: boolean } {
  if (typeof window !== "undefined") {
    try {
      const saved = window.sessionStorage.getItem(SESSION_TOKEN_STORAGE_KEY)?.trim();
      if (saved) {
        return { token: saved, fromSessionStorage: true };
      }
    } catch {
      // Ignore storage access restrictions and fall back to build/dev env token
    }
  }
  return {
    token: (import.meta.env.VITE_ANVAYA_SUPERVISOR_JWT ?? "").trim(),
    fromSessionStorage: false,
  };
}

function isAuthStatusError(err: unknown): boolean {
  return err instanceof BackendApiError && (err.status === 401 || err.status === 403);
}

function createAdapter(tokenOverride: string): {
  api: SupervisorApiClient;
  realtime: RealtimeEventClient;
  modeError: string | null;
} {
  const mode = (import.meta.env.VITE_ANVAYA_DASHBOARD_MODE ?? "demo_mock").toLowerCase();
  if (mode === "live") {
    try {
      const live = new LiveSupervisorAdapter({
        baseUrl: import.meta.env.VITE_ANVAYA_API_BASE_URL ?? "",
        token: tokenOverride,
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

function connectionTone(state: ConnectionState): StatusTone {
  if (state === "connected") return "ok";
  if (state === "auth_failed" || state === "error") return "danger";
  return "warn";
}

export function App() {
  const initialAuth = useMemo(() => readInitialSupervisorToken(), []);
  const [authToken, setAuthToken] = useState(initialAuth.token);
  const [hasSessionOverride, setHasSessionOverride] = useState(initialAuth.fromSessionStorage);
  const [tokenDraft, setTokenDraft] = useState("");
  const [authRequired, setAuthRequired] = useState(false);
  const [reconnectNonce, setReconnectNonce] = useState(0);

  const { api, realtime, modeError } = useMemo(() => createAdapter(authToken), [authToken]);

  const [tab, setTab] = useState<TabId>("operations");
  const [loading, setLoading] = useState(!modeError);
  const [refreshing, setRefreshing] = useState(false);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(modeError);
  const [actionError, setActionError] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [connectionState, setConnectionState] = useState<ConnectionState>(
    modeError ? "error" : api.isDemoAdapter ? "demo_mock" : "connecting",
  );
  const [isDemoData, setIsDemoData] = useState(api.isDemoAdapter && !modeError);
  const [calls, setCalls] = useState<CallSessionRecord[]>([]);
  const [escalations, setEscalations] = useState<EscalationAlert[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [openEscalationsCount, setOpenEscalationsCount] = useState<number | undefined>();
  const [appointmentsBookedToday, setAppointmentsBookedToday] = useState<number | undefined>();
  const [pendingEscalationActions, setPendingEscalationActions] = useState<
    ReadonlyMap<string, EscalationAction>
  >(new Map());
  const pendingEscalationActionsRef = useRef(new Map<string, EscalationAction>());
  const [selectedCallRef, setSelectedCallRef] = useState<string | null>(null);
  const [openNavMenu, setOpenNavMenu] = useState<"operations" | "system" | null>(null);
  const navRef = useRef<HTMLElement | null>(null);
  const navItemRefs = useRef<
    Record<"operations" | "knowledge" | "system" | "analytics", HTMLButtonElement | null>
  >({
    operations: null,
    knowledge: null,
    system: null,
    analytics: null,
  });
  const [pillStyle, setPillStyle] = useState({
    left: 0,
    top: 0,
    width: 0,
    height: 0,
    ready: false,
    animate: false,
  });
  const hasMeasuredPillRef = useRef(false);

  const activeNavGroup: "operations" | "knowledge" | "system" | "analytics" =
    tab === "operations" || tab === "escalations" || tab === "appointments"
      ? "operations"
      : tab === "knowledge"
        ? "knowledge"
        : tab === "integrations" || tab === "audit"
          ? "system"
          : "analytics";

  const updateNavPill = useCallback((shouldAnimate: boolean) => {
    const navEl = navRef.current;
    const activeEl = navItemRefs.current[activeNavGroup];
    if (!navEl || !activeEl) return;
    const navRect = navEl.getBoundingClientRect();
    const activeRect = activeEl.getBoundingClientRect();
    setPillStyle({
      left: activeRect.left - navRect.left - navEl.clientLeft,
      top: activeRect.top - navRect.top - navEl.clientTop,
      width: activeRect.width,
      height: activeRect.height,
      ready: true,
      animate: shouldAnimate,
    });
  }, [activeNavGroup]);

  useLayoutEffect(() => {
    const isFirstPaint = !hasMeasuredPillRef.current;
    updateNavPill(!isFirstPaint);
    if (isFirstPaint && navItemRefs.current[activeNavGroup]) {
      hasMeasuredPillRef.current = true;
    }
  }, [updateNavPill, activeNavGroup, loading, escalations, openEscalationsCount]);

  useEffect(() => {
    const navEl = navRef.current;
    if (!navEl) return;
    const onResize = () => updateNavPill(false);
    window.addEventListener("resize", onResize);
    let observer: ResizeObserver | undefined;
    if (typeof ResizeObserver !== "undefined") {
      observer = new ResizeObserver(onResize);
      observer.observe(navEl);
    }
    return () => {
      window.removeEventListener("resize", onResize);
      observer?.disconnect();
    };
  }, [updateNavPill]);

  useEffect(() => {
    if (!openNavMenu) return;
    const handlePointerDown = (event: PointerEvent) => {
      if (navRef.current && !navRef.current.contains(event.target as Node)) {
        setOpenNavMenu(null);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpenNavMenu(null);
      }
    };
    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [openNavMenu]);

  const pushToast = useCallback((tone: ToastMessage["tone"], message: string) => {
    const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev.slice(-2), { id, tone, message }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, 4500);
  }, []);

  function applySnapshot(snap: SupervisorSnapshot) {
    setIsDemoData(snap.isDemoData);
    setCalls(snap.calls);
    setEscalations(snap.escalations);
    setAuditLogs(snap.auditLogs);
    setOpenEscalationsCount(snap.overview?.openEscalationsCount);
    setAppointmentsBookedToday(snap.overview?.appointmentsBookedToday);
    setLastUpdatedAt(new Date().toLocaleTimeString());
  }

  async function refreshSnapshot(manual = false) {
    if (manual) setRefreshing(true);
    try {
      applySnapshot(await api.fetchSnapshot());
      if (manual) pushToast("ok", "Supervisor snapshot refreshed.");
    } catch (err: unknown) {
      if (manual) {
        const msg = errorMessage(err, "Could not refresh snapshot.");
        setActionError(msg);
        pushToast("danger", msg);
      } else {
        throw err;
      }
    } finally {
      if (manual) setRefreshing(false);
    }
  }

  useEffect(() => {
    if (modeError) return;
    let active = true;
    setLoading(true);
    setError(null);
    setAuthRequired(false);

    api
      .fetchSnapshot()
      .then((snap) => {
        if (!active) return;
        setIsDemoData(snap.isDemoData);
        setOpenEscalationsCount(snap.overview?.openEscalationsCount);
        setAppointmentsBookedToday(snap.overview?.appointmentsBookedToday);
        setLastUpdatedAt(new Date().toLocaleTimeString());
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
        const msg = err instanceof Error ? err.message : "Failed to load backend snapshot";
        setError(msg);
        if (isAuthStatusError(err)) {
          setAuthRequired(true);
          setConnectionState("auth_failed");
        } else {
          setConnectionState("error");
        }
        setLoading(false);
      });

    const disconnect = realtime.connect(
      (evt) => {
        setLastUpdatedAt(new Date().toLocaleTimeString());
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
      (state) => {
        setConnectionState(state);
        if (state === "auth_failed") {
          setAuthRequired(true);
        }
      },
    );

    return () => {
      active = false;
      disconnect();
    };
  }, [api, realtime, modeError, reconnectNonce]);

  function applyContractEvent(evt: ContractRealtimeEvent) {
    const callId = typeof evt.payload.call_id === "string" ? evt.payload.call_id : null;
    if (evt.event_type === "call.started" && callId) {
      const rawLang = typeof evt.payload.language === "string" ? evt.payload.language : "en";
      const sseLanguage =
        rawLang === "hi" ||
        rawLang === "hinglish" ||
        rawLang === "kn" ||
        rawLang === "kanglish"
          ? rawLang
          : "en";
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
            language: sseLanguage,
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
        prev.map((call) => applyCallContractEvent(call, evt)),
      );
    } else if (evt.event_type === "patient.verified" && callId) {
      setCalls((prev) =>
        prev.map((call) => applyCallContractEvent(call, evt)),
      );
    } else if (evt.event_type === "journey.transitioned" && callId) {
      setCalls((prev) =>
        prev.map((call) => applyCallContractEvent(call, evt)),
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
            status: "OPEN",
            assignedStaff: null,
            createdAt: evt.occurred_at,
          },
          ...prev,
        ];
      });
    } else if (evt.event_type === "escalation.resolved") {
      const escId =
        typeof evt.payload.escalation_id === "string" ? evt.payload.escalation_id : "";
      const status = isEscalationStatus(evt.payload.status)
        ? evt.payload.status
        : "RESOLVED";
      setEscalations((prev) =>
        prev.map((e) => (e.id === escId ? { ...e, status } : e)),
      );
    } else if (evt.event_type === "escalation.transfer_updated") {
      const escId =
        typeof evt.payload.escalation_id === "string" ? evt.payload.escalation_id : "";
      const txState =
        typeof evt.payload.transfer_state === "string"
          ? evt.payload.transfer_state
          : undefined;
      const destType =
        typeof evt.payload.destination_type === "string"
          ? evt.payload.destination_type
          : null;
      const failReason =
        typeof evt.payload.failure_reason === "string"
          ? evt.payload.failure_reason
          : null;
      setEscalations((prev) =>
        prev.map((e) =>
          e.id === escId
            ? {
                ...e,
                ...(txState ? { transferState: txState } : {}),
                ...(destType ? { transferDestinationType: destType } : {}),
                transferFailureReason: failReason,
              }
            : e,
        ),
      );
    } else if (
      (evt.event_type === "appointment.booked" ||
        evt.event_type === "appointment.rescheduled" ||
        evt.event_type === "appointment.cancelled") &&
      callId
    ) {
      setCalls((prev) =>
        prev.map((call) => applyCallContractEvent(call, evt)),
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
    () => computeDashboardMetrics(calls, escalations, isDemoData, openEscalationsCount),
    [calls, escalations, isDemoData, openEscalationsCount],
  );

  const selectedCall = useMemo(
    () => calls.find((c) => c.callRef === selectedCallRef) ?? null,
    [calls, selectedCallRef],
  );
  const selectedJourneyId = selectedCall?.extractedInfo?.journey_id;

  useEffect(() => {
    if (!selectedCallRef || api.isDemoAdapter || !api.fetchCallDetails) return;
    let active = true;
    api
      .fetchCallDetails(selectedCallRef, selectedJourneyId)
      .then((details) => {
        if (!active) return;
        setCalls((prev) =>
          prev.map((c) => {
            if (c.callRef !== selectedCallRef) return c;
            return {
              ...c,
              ...(details.language ? { language: details.language } : {}),
              ...(details.journeyHistory ? { journeyHistory: details.journeyHistory } : {}),
              ...(details.toolCalls ? { toolCalls: details.toolCalls } : {}),
              ...(details.extractedInfo
                ? { extractedInfo: { ...c.extractedInfo, ...details.extractedInfo } }
                : {}),
            };
          }),
        );
      })
      .catch(() => {
        // Call details enrichment is best-effort; snapshot state remains intact
      });
    return () => {
      active = false;
    };
  }, [api, selectedCallRef, selectedJourneyId]);

  function handleTokenSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cleaned = tokenDraft.trim().replace(/^Bearer\s+/i, "");
    if (!cleaned) return;
    try {
      window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, cleaned);
      setHasSessionOverride(true);
    } catch {
      // Keep in-memory token if storage is unavailable
    }
    setTokenDraft("");
    setError(null);
    setActionError(null);
    setAuthRequired(false);
    setAuthToken(cleaned);
    setReconnectNonce((prev) => prev + 1);
  }

  function handleResetSessionToken() {
    try {
      window.sessionStorage.removeItem(SESSION_TOKEN_STORAGE_KEY);
    } catch {
      // Ignore storage failures
    }
    setHasSessionOverride(false);
    setError(null);
    setActionError(null);
    setAuthRequired(false);
    setAuthToken((import.meta.env.VITE_ANVAYA_SUPERVISOR_JWT ?? "").trim());
    setReconnectNonce((prev) => prev + 1);
  }

  function handleRetryConnection() {
    setError(null);
    setActionError(null);
    setAuthRequired(false);
    setReconnectNonce((prev) => prev + 1);
  }

  async function handleRequestTransfer(
    escalationId: string,
    destinationType: string,
    notes?: string,
  ) {
    if (!api.requestEscalationTransfer) return;
    setActionError(null);
    try {
      const res = await api.requestEscalationTransfer(escalationId, destinationType, notes);
      setEscalations((prev) =>
        prev.map((e) =>
          e.id === escalationId
            ? {
                ...e,
                transferState: res.transferState,
                transferDestinationType: destinationType,
                transferFailureReason: res.failureReason ?? null,
              }
            : e,
        ),
      );
      pushToast(
        res.transferState === "TRANSFER_FAILED" ? "warn" : "ok",
        `Transfer state: ${res.transferState}. ${res.fallbackInstructions}`,
      );
    } catch (err: unknown) {
      setActionError(errorMessage(err, "Failed to request desk transfer."));
    }
  }

  async function handleEscalationAction(
    escalationId: string,
    action: EscalationAction,
    notes?: string,
  ) {
    if (pendingEscalationActionsRef.current.has(escalationId)) return;

    const escalation = escalations.find((item) => item.id === escalationId);
    const canClaim = action === "CLAIM" && escalation?.status === "OPEN";
    const canResolve =
      action === "RESOLVE" &&
      (escalation?.status === "OPEN" || escalation?.status === "CLAIMED");
    if (!canClaim && !canResolve) return;

    pendingEscalationActionsRef.current.set(escalationId, action);
    setPendingEscalationActions(new Map(pendingEscalationActionsRef.current));
    setActionError(null);
    try {
      try {
        if (action === "CLAIM") {
          await api.acknowledgeEscalation(escalationId, "Supervisor On-Duty");
        } else {
          await api.resolveEscalation(
            escalationId,
            "Supervisor On-Duty",
            notes || "Handled and routed via Supervisor Console",
          );
        }
      } catch (err: unknown) {
        if (isAuthStatusError(err)) {
          setAuthRequired(true);
          setConnectionState("auth_failed");
        }
        const message = errorMessage(
          err,
          action === "CLAIM" ? "Failed to claim escalation" : "Failed to resolve escalation",
        );
        setActionError(message);
        try {
          await refreshSnapshot();
        } catch (refreshError: unknown) {
          setActionError(
            `${message} Dashboard refresh failed: ${errorMessage(refreshError, "Unknown refresh error")}`,
          );
        }
        return;
      }

      const nextStatus = action === "CLAIM" ? "CLAIMED" : "RESOLVED";
      setEscalations((prev) =>
        prev.map((item) =>
          item.id === escalationId
            ? {
                ...item,
                status: nextStatus,
                assignedStaff: "Supervisor On-Duty",
              }
            : item,
        ),
      );
      if (action === "RESOLVE") {
        setOpenEscalationsCount((prev) =>
          prev === undefined ? undefined : Math.max(0, prev - 1),
        );
      }

      try {
        await refreshSnapshot();
        pushToast(
          "ok",
          action === "CLAIM"
            ? "Escalation claimed and assigned."
            : "Escalation marked as resolved.",
        );
      } catch (err: unknown) {
        const verb = action === "CLAIM" ? "claimed" : "resolved";
        setActionError(
          `Escalation was ${verb}, but dashboard refresh failed: ${errorMessage(err, "Unknown refresh error")}`,
        );
      }
    } finally {
      pendingEscalationActionsRef.current.delete(escalationId);
      setPendingEscalationActions(new Map(pendingEscalationActionsRef.current));
    }
  }

  const connLabel = `${isDemoData ? "DEMO MODE" : "LIVE"} · ${connectionState.replace(/_/g, " ")}`;

  return (
    <div>
      <AppHeader
        subtitle="Hospital Operations Supervisor Console"
        navLinkHref={
          isInternalSimulatorEnabled() ? "/patient" : undefined
        }
        navLinkLabel={
          isInternalSimulatorEnabled() ? "Patient Receptionist" : undefined
        }
        rightSlot={
          <StatusBadge
            tone={connectionTone(connectionState)}
            icon={
              connectionState === "connected" ? (
                <IconActivity size={12} />
              ) : connectionState === "auth_failed" || connectionState === "error" ? (
                <IconAlertTriangle size={12} />
              ) : (
                <IconClock size={12} />
              )
            }
          >
            {connLabel}
          </StatusBadge>
        }
      />

      {isDemoData && (
        <div className="demo-banner" role="status">
          DEMO DATA MODE: Displaying explicit mock records via MockSupervisorAdapter.
          Set VITE_ANVAYA_DASHBOARD_MODE=live when the FastAPI backend is running.
        </div>
      )}

      <div className="nav-bar">
        <nav ref={navRef} className="nav-tabs" aria-label="Dashboard Sections">
          <span
            className="nav-active-pill"
            aria-hidden="true"
            style={{
              transform: `translate3d(${pillStyle.left}px, ${pillStyle.top}px, 0)`,
              width: `${pillStyle.width}px`,
              height: `${pillStyle.height}px`,
              opacity: pillStyle.ready ? 1 : 0,
              transition: pillStyle.animate ? undefined : "none",
            }}
          />
          <div className={`nav-dropdown ${openNavMenu === "operations" ? "open" : ""}`}>
            <button
              ref={(el) => {
                navItemRefs.current.operations = el;
              }}
              type="button"
              className={`nav-tab nav-dropdown-trigger ${
                activeNavGroup === "operations" ? "active" : ""
              }`}
              aria-haspopup="menu"
              aria-expanded={openNavMenu === "operations"}
              onClick={() =>
                setOpenNavMenu((prev) => (prev === "operations" ? null : "operations"))
              }
            >
              <span>Operations</span>
              {metrics.pendingEscalations > 0 && (
                <span className="nav-count-pill">{metrics.pendingEscalations}</span>
              )}
              <svg
                className="nav-chevron"
                width="12"
                height="12"
                viewBox="0 0 12 12"
                fill="none"
                aria-hidden="true"
              >
                <path
                  d="M3 4.5L6 7.5L9 4.5"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>
            <div className="nav-dropdown-menu" role="menu" aria-label="Operations">
              <button
                type="button"
                role="menuitem"
                className={`nav-dropdown-item ${tab === "operations" ? "active" : ""}`}
                aria-current={tab === "operations" ? "page" : undefined}
                onClick={() => {
                  setTab("operations");
                  setOpenNavMenu(null);
                }}
              >
                <span>Live Operations</span>
              </button>
              <button
                type="button"
                role="menuitem"
                className={`nav-dropdown-item ${tab === "escalations" ? "active" : ""}`}
                aria-current={tab === "escalations" ? "page" : undefined}
                onClick={() => {
                  setTab("escalations");
                  setOpenNavMenu(null);
                }}
              >
                <span>Escalation Centre ({metrics.pendingEscalations})</span>
              </button>
              <button
                type="button"
                role="menuitem"
                className={`nav-dropdown-item ${tab === "appointments" ? "active" : ""}`}
                aria-current={tab === "appointments" ? "page" : undefined}
                onClick={() => {
                  setTab("appointments");
                  setOpenNavMenu(null);
                }}
              >
                <span>Appointments</span>
              </button>
            </div>
          </div>

          <button
            ref={(el) => {
              navItemRefs.current.knowledge = el;
            }}
            type="button"
            className={`nav-tab ${activeNavGroup === "knowledge" ? "active" : ""}`}
            aria-current={tab === "knowledge" ? "page" : undefined}
            onClick={() => {
              setTab("knowledge");
              setOpenNavMenu(null);
            }}
          >
            Knowledge Base
          </button>

          <div className={`nav-dropdown ${openNavMenu === "system" ? "open" : ""}`}>
            <button
              ref={(el) => {
                navItemRefs.current.system = el;
              }}
              type="button"
              className={`nav-tab nav-dropdown-trigger ${
                activeNavGroup === "system" ? "active" : ""
              }`}
              aria-haspopup="menu"
              aria-expanded={openNavMenu === "system"}
              onClick={() => setOpenNavMenu((prev) => (prev === "system" ? null : "system"))}
            >
              <span>System</span>
              <svg
                className="nav-chevron"
                width="12"
                height="12"
                viewBox="0 0 12 12"
                fill="none"
                aria-hidden="true"
              >
                <path
                  d="M3 4.5L6 7.5L9 4.5"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>
            <div className="nav-dropdown-menu" role="menu" aria-label="System">
              <button
                type="button"
                role="menuitem"
                className={`nav-dropdown-item ${tab === "integrations" ? "active" : ""}`}
                aria-current={tab === "integrations" ? "page" : undefined}
                onClick={() => {
                  setTab("integrations");
                  setOpenNavMenu(null);
                }}
              >
                <span>Integrations &amp; Comms</span>
              </button>
              <button
                type="button"
                role="menuitem"
                className={`nav-dropdown-item ${tab === "audit" ? "active" : ""}`}
                aria-current={tab === "audit" ? "page" : undefined}
                onClick={() => {
                  setTab("audit");
                  setOpenNavMenu(null);
                }}
              >
                <span>Audit History ({auditLogs.length})</span>
              </button>
            </div>
          </div>

          <button
            ref={(el) => {
              navItemRefs.current.analytics = el;
            }}
            type="button"
            className={`nav-tab ${activeNavGroup === "analytics" ? "active" : ""}`}
            aria-current={tab === "analytics" ? "page" : undefined}
            onClick={() => {
              setTab("analytics");
              setOpenNavMenu(null);
            }}
          >
            Analytics
          </button>
        </nav>

        <div className="nav-sync-meta">
          {lastUpdatedAt && <span className="nav-updated-at">Updated {lastUpdatedAt}</span>}
          <button
            type="button"
            className="btn btn-compact"
            onClick={() => void refreshSnapshot(true)}
            disabled={loading || refreshing}
          >
            <IconRefreshCw size={12} />
            {refreshing ? "Refreshing…" : "Refresh"}
          </button>
        </div>
      </div>

      <main className="main-container">
        {loading ? (
          <SkeletonPanel rows={5} label="Loading supervisor console" />
        ) : error ? (
          <section className="panel auth-recovery-panel" aria-label="Connection Error Recovery">
            <div role="alert" style={{ marginBottom: authRequired ? 12 : 0 }}>
              <strong>Backend Connection Error:</strong> {error}
            </div>
            {authRequired ? (
              <form className="auth-recovery-form" onSubmit={handleTokenSubmit}>
                <p className="auth-recovery-help">
                  Your supervisor bearer token is missing, invalid, or expired. Mint a fresh
                  short-lived local token with{" "}
                  <code>
                    cd backend &amp;&amp; .\.venv\Scripts\python.exe scripts/mint_dev_token.py --role
                    supervisor --ttl-seconds 1800
                  </code>{" "}
                  and paste it below to reconnect cleanly.
                </p>
                <div className="auth-recovery-controls">
                  <input
                    type="password"
                    aria-label="Fresh supervisor bearer token"
                    placeholder="Paste fresh supervisor bearer JWT"
                    value={tokenDraft}
                    onChange={(e) => setTokenDraft(e.target.value)}
                  />
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={!tokenDraft.trim()}
                  >
                    Apply Token &amp; Reconnect
                  </button>
                  <button type="button" className="btn" onClick={handleRetryConnection}>
                    Retry Connection
                  </button>
                  {hasSessionOverride && (
                    <button type="button" className="btn" onClick={handleResetSessionToken}>
                      Reset Session Token
                    </button>
                  )}
                </div>
              </form>
            ) : (
              <div style={{ marginTop: 12 }}>
                <button type="button" className="btn" onClick={handleRetryConnection}>
                  Retry Connection
                </button>
              </div>
            )}
          </section>
        ) : (
          <>
            {authRequired && (
              <section className="panel auth-recovery-panel" role="alert" aria-label="Re-authenticate Supervisor">
                <div style={{ marginBottom: 10 }}>
                  <strong>Supervisor Authentication Required:</strong> Active session bearer token
                  was rejected by the backend (HTTP 401/403). Supply a fresh short-lived token to
                  restore real-time SSE and supervisor actions.
                </div>
                <form className="auth-recovery-form" onSubmit={handleTokenSubmit}>
                  <div className="auth-recovery-controls">
                    <input
                      type="password"
                      aria-label="Fresh supervisor bearer token"
                      placeholder="Paste fresh supervisor bearer JWT"
                      value={tokenDraft}
                      onChange={(e) => setTokenDraft(e.target.value)}
                    />
                    <button
                      type="submit"
                      className="btn btn-primary"
                      disabled={!tokenDraft.trim()}
                    >
                      Apply Token &amp; Reconnect
                    </button>
                    {hasSessionOverride && (
                      <button type="button" className="btn" onClick={handleResetSessionToken}>
                        Reset Session Token
                      </button>
                    )}
                  </div>
                </form>
              </section>
            )}
            {actionError && (
              <AlertBanner tone="danger" role="alert" title="Action Error">
                {actionError}
              </AlertBanner>
            )}
            <OverviewBar
              metrics={metrics}
              calls={calls}
              isDemoData={isDemoData}
              appointmentsBookedToday={appointmentsBookedToday}
            />

            <div key={tab} className="tab-transition-stage">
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
                  pendingCount={metrics.pendingEscalations}
                  pendingActions={pendingEscalationActions}
                  onAcknowledge={(id) => void handleEscalationAction(id, "CLAIM")}
                  onResolve={(id, notes) => void handleEscalationAction(id, "RESOLVE", notes)}
                  onRequestTransfer={
                    api.requestEscalationTransfer
                      ? (id, dest, notes) => void handleRequestTransfer(id, dest, notes)
                      : undefined
                  }
                />
              )}

              {tab === "appointments" && (
                <AppointmentsPanel
                  api={api}
                  calls={calls}
                  appointmentsBookedToday={appointmentsBookedToday}
                />
              )}

              {tab === "knowledge" && (
                <KnowledgePanel api={api} onNotify={pushToast} />
              )}

              {tab === "integrations" && (
                <IntegrationsPanel api={api} onNotify={pushToast} />
              )}

              {tab === "audit" && <AuditHistoryPanel logs={auditLogs} />}

              {tab === "analytics" && (
                <AnalyticsPanel
                  metrics={metrics}
                  escalationCount={escalations.length}
                  isDemoData={isDemoData}
                  calls={calls}
                  escalations={escalations}
                />
              )}
            </div>
          </>
        )}
      </main>
      <ToastList
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((item) => item.id !== id))}
      />
    </div>
  );
}
