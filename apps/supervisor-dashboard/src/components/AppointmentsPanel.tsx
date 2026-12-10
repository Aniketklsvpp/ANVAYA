import { FormEvent, useCallback, useEffect, useState } from "react";
import type { SupervisorApiClient } from "../api/client";
import type { CallSessionRecord, OperationalAvailabilityData } from "../types/supervisor";
import { formatShortId, formatTimestampLabel } from "../utils/formatters";
import { IconCalendar, IconCheckCircle, IconClock, IconRefreshCw } from "./ui/Icons";
import { AlertBanner, EmptyState, SkeletonPanel, StatusBadge } from "./ui/UiPrimitives";

interface AppointmentsPanelProps {
  api: SupervisorApiClient;
  calls: readonly CallSessionRecord[];
  appointmentsBookedToday?: number;
}

function defaultHospitalDate(): string {
  try {
    return new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

export function AppointmentsPanel({
  api,
  calls,
  appointmentsBookedToday,
}: AppointmentsPanelProps) {
  const [dateFilter, setDateFilter] = useState(defaultHospitalDate);
  const [departmentId, setDepartmentId] = useState("");
  const [data, setData] = useState<OperationalAvailabilityData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAvailability = useCallback(
    async (date: string, deptId: string) => {
      if (!api.fetchOperationalAvailability) return;
      setLoading(true);
      setError(null);
      try {
        const res = await api.fetchOperationalAvailability({
          dateFrom: date,
          dateTo: date,
          departmentId: deptId || undefined,
        });
        setData(res);
      } catch (err: unknown) {
        setError(
          err instanceof Error
            ? err.message
            : "Could not load department and slot availability.",
        );
      } finally {
        setLoading(false);
      }
    },
    [api],
  );

  useEffect(() => {
    void loadAvailability(dateFilter, departmentId);
  }, [loadAvailability, dateFilter, departmentId]);

  const bookedCallSessions = calls.filter((c) => c.bookingCompleted);

  function handleSearchSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    void loadAvailability(dateFilter, departmentId);
  }

  return (
    <section className="panel" aria-label="Appointments and Availability">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">
            <IconCalendar size={16} />
            Appointments &amp; Live Slot Availability
          </h2>
          <p className="panel-subtitle">
            Real-time branch departments, doctor rosters, and open slots from PostgreSQL.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <StatusBadge tone="ok" icon={<IconCheckCircle size={12} />} preserveCase>
            {appointmentsBookedToday !== undefined
              ? `${appointmentsBookedToday} booked today`
              : `${bookedCallSessions.length} call bookings`}
          </StatusBadge>
          <button
            type="button"
            className="btn"
            onClick={() => void loadAvailability(dateFilter, departmentId)}
            disabled={loading}
          >
            <IconRefreshCw size={14} />
            Refresh Slots
          </button>
        </div>
      </div>

      <AlertBanner tone="info" className="panel-info-gap">
        Patient-level appointment rosters remain restricted behind individual OTP verification.
        Supervisors view aggregate booking counts, session milestones, and live slot inventory.
      </AlertBanner>

      <form
        className="toolbar-row"
        style={{ marginTop: 14 }}
        onSubmit={handleSearchSubmit}
      >
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, fontWeight: 600 }}>
            <span>Department</span>
            <select
              className="select-compact"
              aria-label="Filter slots by department"
              value={departmentId}
              onChange={(e) => setDepartmentId(e.target.value)}
              disabled={loading}
            >
              <option value="">All departments</option>
              {(data?.departments ?? []).map((dept) => (
                <option key={dept.id} value={dept.id}>
                  {dept.name}
                </option>
              ))}
            </select>
          </label>
          <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, fontWeight: 600 }}>
            <span>Date</span>
            <input
              type="date"
              className="input-compact"
              aria-label="Filter slots by date"
              value={dateFilter}
              onChange={(e) => setDateFilter(e.target.value)}
              disabled={loading}
            />
          </label>
        </div>
        <button type="submit" className="btn btn-primary" disabled={loading}>
          Check Slots
        </button>
      </form>

      {error && (
        <AlertBanner tone="danger" role="alert">
          {error}
        </AlertBanner>
      )}

      {loading && !data ? (
        <SkeletonPanel rows={4} label="Loading schedule and slots" />
      ) : data ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {!data.branchScoped && (
            <AlertBanner tone="warn">
              No branch ID configured in this console session; showing hospital doctors without branch slot inventory.
            </AlertBanner>
          )}

          <div>
            <div className="kpi-label" style={{ marginBottom: 8 }}>
              Open Appointment Slots ({data.slots.length})
            </div>
            {data.slots.length === 0 ? (
              <EmptyState
                icon={<IconClock size={20} />}
                title="No open slots found for this date and department."
                description="All seeded slots may already be booked or outside the selected date. Try another date."
              />
            ) : (
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th scope="col">Doctor</th>
                      <th scope="col">Department</th>
                      <th scope="col">Date</th>
                      <th scope="col">Time</th>
                      <th scope="col">Consultation Type</th>
                      <th scope="col">Availability</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.slots.map((slot) => (
                      <tr key={slot.slotId}>
                        <td>
                          <strong>{slot.doctorName}</strong>
                        </td>
                        <td>{slot.departmentName}</td>
                        <td className="mono">{slot.localDate}</td>
                        <td className="mono">{slot.localStartTime}</td>
                        <td>{slot.consultationType.replace(/_/g, " ")}</td>
                        <td>
                          <StatusBadge tone={slot.available ? "ok" : "warn"}>
                            {slot.available ? "Available" : "Unavailable"}
                          </StatusBadge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div>
            <div className="kpi-label" style={{ marginBottom: 8 }}>
              Active Doctors &amp; Spoken Languages ({data.doctors.length})
            </div>
            <div className="kv-grid">
              {data.doctors.map((doc) => (
                <div key={doc.id} className="kv-box">
                  <div style={{ fontWeight: 700, fontSize: 13 }}>{doc.fullName}</div>
                  <div className="muted-text">
                    {doc.departmentName} · {doc.specialization}
                  </div>
                  <div style={{ marginTop: 6, display: "flex", gap: 4, flexWrap: "wrap" }}>
                    <StatusBadge tone={doc.acceptingNewPatients ? "ok" : "neutral"}>
                      {doc.acceptingNewPatients ? "Accepting New" : "Existing Only"}
                    </StatusBadge>
                    {doc.languages.map((lang) => (
                      <StatusBadge key={lang} tone="neutral">
                        {lang}
                      </StatusBadge>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div>
            <div className="kpi-label" style={{ marginBottom: 8 }}>
              Call Sessions With Confirmed Bookings ({bookedCallSessions.length})
            </div>
            {bookedCallSessions.length === 0 ? (
              <div className="empty-state">
                No call-linked confirmed bookings in the current snapshot window.
              </div>
            ) : (
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th scope="col">Call Ref</th>
                      <th scope="col">Start Time</th>
                      <th scope="col">Language</th>
                      <th scope="col">Current Stage</th>
                      <th scope="col">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {bookedCallSessions.map((call) => (
                      <tr key={call.callRef}>
                        <td className="mono" title={call.callRef}>
                          {formatShortId(call.callRef)}
                        </td>
                        <td className="mono">{formatTimestampLabel(call.startTime)}</td>
                        <td>
                          <StatusBadge tone="neutral">{call.language}</StatusBadge>
                        </td>
                        <td>{call.currentOperation}</td>
                        <td>
                          <StatusBadge tone="ok" icon={<IconCheckCircle size={11} />}>
                            Confirmed
                          </StatusBadge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      ) : null}
    </section>
  );
}
