import { useCallback, useEffect, useState } from "react";
import type { SupervisorApiClient } from "../api/client";
import type { IntegrationsSnapshot } from "../types/supervisor";
import { formatShortId, formatTimestampLabel } from "../utils/formatters";
import { AlertBanner, EmptyState, SkeletonPanel, StatusBadge } from "./ui/UiPrimitives";

interface IntegrationsPanelProps {
  api: SupervisorApiClient;
  onNotify: (tone: "ok" | "warn" | "danger", message: string) => void;
}

function notifTone(status: string): "ok" | "warn" | "danger" | "neutral" {
  if (status === "DELIVERED" || status === "SENT") return "ok";
  if (status === "QUEUED" || status === "DISPATCHED" || status === "RETRY_PENDING") return "warn";
  if (status === "FAILED") return "danger";
  return "neutral";
}

export function IntegrationsPanel({ api, onNotify }: IntegrationsPanelProps) {
  const [snapshot, setSnapshot] = useState<IntegrationsSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retryingId, setRetryingId] = useState<string | null>(null);

  const loadIntegrations = useCallback(async () => {
    if (!api.fetchIntegrationsSnapshot) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await api.fetchIntegrationsSnapshot();
      setSnapshot(data);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load integration readiness.");
    } finally {
      setLoading(false);
    }
  }, [api]);

  useEffect(() => {
    void loadIntegrations();
  }, [loadIntegrations]);

  async function handleRetry(notificationId: string) {
    if (!api.retryNotification) return;
    setRetryingId(notificationId);
    try {
      const updated = await api.retryNotification(notificationId);
      setSnapshot((prev) =>
        prev
          ? {
              ...prev,
              recentNotifications: prev.recentNotifications.map((n) =>
                n.notificationId === notificationId ? updated : n,
              ),
            }
          : prev,
      );
      onNotify(
        updated.status === "SENT" || updated.status === "DELIVERED" ? "ok" : "warn",
        `Retry finished with status ${updated.status}.`,
      );
    } catch (err: unknown) {
      onNotify("danger", err instanceof Error ? err.message : "Notification retry failed.");
    } finally {
      setRetryingId(null);
    }
  }

  if (loading) {
    return <SkeletonPanel rows={4} label="Loading integrations and communication status" />;
  }

  return (
    <div style={{ display: "grid", gap: 16 }}>
      {error && (
        <AlertBanner tone="danger" role="alert" title="Integration Readiness Error">
          {error}
        </AlertBanner>
      )}

      {snapshot && (
        <section className="panel" aria-label="Real-World Integrations Readiness">
          <div className="panel-header">
            <div>
              <h2 className="panel-title">Telephony, HIS/EMR & Messaging Readiness</h2>
              <p className="panel-subtitle">
                Honest separation between local simulated workflows and external live hospital infrastructure.
              </p>
            </div>
            <button type="button" className="btn" onClick={() => void loadIntegrations()}>
              Refresh Readiness
            </button>
          </div>

          <div className="readiness-grid">
            <div className="readiness-subcard">
              <div className="readiness-subcard-title">
                Telephony Provider ({snapshot.telephony.telephonyProvider})
              </div>
              <div className="readiness-pill-row">
                <StatusBadge tone={snapshot.telephony.localVoiceWorkerReady ? "ok" : "neutral"}>
                  Local worker:{" "}
                  {snapshot.telephony.localVoiceWorkerReady
                    ? "Configuration present"
                    : "Configuration unavailable"}
                </StatusBadge>
                <StatusBadge tone={snapshot.telephony.sipTrunkReady ? "ok" : "neutral"}>
                  SIP Trunk:{" "}
                  {snapshot.telephony.sipTrunkReady ? "Configured (not verified)" : "Not Configured"}
                </StatusBadge>
                <StatusBadge tone={snapshot.telephony.livekitConnectivityReady ? "ok" : "neutral"}>
                  LiveKit connectivity:{" "}
                  {snapshot.telephony.livekitConnectivityReady ? "Verified" : "Not verified"}
                </StatusBadge>
                <StatusBadge
                  tone={
                    snapshot.telephony.pstnOperational
                      ? "ok"
                      : snapshot.telephony.telephonyProvider === "livekit_sip"
                        ? "neutral"
                        : "danger"
                  }
                >
                  Live PSTN:{" "}
                  {snapshot.telephony.pstnOperational
                    ? "Verified"
                    : snapshot.telephony.telephonyProvider === "livekit_sip"
                      ? "Not verified"
                      : "Blocked (Needs Carrier/DID)"}
                </StatusBadge>
              </div>
              <p className="muted-text" style={{ fontSize: 12, marginTop: 8, marginBottom: 0 }}>
                {snapshot.telephony.detail}
              </p>
            </div>

            <div className="readiness-subcard">
              <div className="readiness-subcard-title">
                HIS / EMR Adapter ({snapshot.his.providerMode})
              </div>
              <div className="readiness-pill-row">
                <StatusBadge tone={snapshot.his.operational ? "ok" : "danger"}>
                  Operational: {snapshot.his.operational ? "Yes" : "No"}
                </StatusBadge>
                <StatusBadge tone={snapshot.his.fhirBaseUrlConfigured ? "ok" : "neutral"}>
                  FHIR R4 URL: {snapshot.his.fhirBaseUrlConfigured ? "Configured" : "Not Configured"}
                </StatusBadge>
              </div>
              <p className="muted-text" style={{ fontSize: 12, marginTop: 8, marginBottom: 0 }}>
                {snapshot.his.detail}
              </p>
            </div>

            <div className="readiness-subcard">
              <div className="readiness-subcard-title">
                Patient Messaging ({snapshot.notifications.notificationProviderMode})
              </div>
              <div className="readiness-pill-row">
                {Object.entries(snapshot.notifications.channels).map(([channel, info]) => {
                  const configured = Boolean(info.configured);
                  return (
                    <StatusBadge key={channel} tone={configured ? "ok" : "neutral"}>
                      {channel}: {configured ? "Configured (not verified)" : "Mock / Unconfigured"}
                    </StatusBadge>
                  );
                })}
              </div>
              <p className="muted-text" style={{ fontSize: 12, marginTop: 8, marginBottom: 0 }}>
                Auto Appointment Triggers:{" "}
                {snapshot.notifications.eventTriggersEnabled ? "Enabled" : "Disabled"}
              </p>
            </div>
          </div>
        </section>
      )}

      <section className="panel" aria-label="Notification Delivery History">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Notification Delivery & Retry Queue</h2>
            <p className="panel-subtitle">
              Durable outbound patient communications with consent enforcement, masked destinations, and signed delivery tracking.
            </p>
          </div>
        </div>

        {!snapshot || snapshot.recentNotifications.length === 0 ? (
          <EmptyState
            title="No notifications dispatched yet."
            description="Appointment confirmations, reminders, and escalation callbacks will appear here with provider status."
          />
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Channel</th>
                  <th>Template / Event</th>
                  <th>Destination</th>
                  <th>Provider</th>
                  <th>Status</th>
                  <th>Retries</th>
                  <th>Error / Action</th>
                </tr>
              </thead>
              <tbody>
                {snapshot.recentNotifications.map((item) => (
                  <tr key={item.notificationId}>
                    <td className="mono">{formatShortId(item.notificationId)}</td>
                    <td>{item.channel}</td>
                    <td>
                      {item.templateCode ?? "-"}
                      {item.triggerEvent ? ` (${item.triggerEvent})` : ""}
                      <div className="muted-text" style={{ fontSize: 11 }}>
                        {formatTimestampLabel(item.createdAt)}
                      </div>
                    </td>
                    <td className="mono">{item.destinationMasked ?? "-"}</td>
                    <td>{item.providerName ?? "mock"}</td>
                    <td>
                      <StatusBadge tone={notifTone(item.status)}>{item.status}</StatusBadge>
                    </td>
                    <td>{item.retryCount}</td>
                    <td>
                      {item.lastError && (
                        <div style={{ fontSize: 11, marginBottom: 4 }}>{item.lastError}</div>
                      )}
                      {(item.status === "FAILED" || item.status === "RETRY_PENDING") &&
                        api.retryNotification && (
                          <button
                            type="button"
                            className="btn"
                            disabled={retryingId === item.notificationId}
                            onClick={() => void handleRetry(item.notificationId)}
                          >
                            {retryingId === item.notificationId ? "Retrying…" : "Retry"}
                          </button>
                        )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
