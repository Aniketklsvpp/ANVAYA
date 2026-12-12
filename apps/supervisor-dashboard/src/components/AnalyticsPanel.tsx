import { useMemo, useState } from "react";
import type { CallSessionRecord, EscalationAlert } from "../types/supervisor";
import type { ComputedDashboardMetrics } from "../utils/metrics";
import { EmptyState } from "./ui/UiPrimitives";

interface AnalyticsPanelProps {
  metrics: ComputedDashboardMetrics;
  escalationCount: number;
  isDemoData: boolean;
  calls?: readonly CallSessionRecord[];
  escalations?: readonly EscalationAlert[];
}

type ChartView = "activity" | "latency" | "reliability";

interface TimeBucket {
  key: string;
  label: string;
  fullTimestamp: string;
  calls: number;
  completed: number;
  bookings: number;
  escalations: number;
  failedOps: number;
  avgLatencyMs: number | null;
}

interface ParsedTimestamp {
  key: string;
  label: string;
  sortTs: number;
  dayKey: string | null;
  fullTimestamp: string;
}

function parseOperationalTimestamp(raw: string): ParsedTimestamp | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;

  const timeOnly = /^(\d{1,2}):(\d{2})(?::(\d{2}))?$/.exec(trimmed);
  if (timeOnly) {
    const hh = Number(timeOnly[1]);
    const mm = Number(timeOnly[2]);
    const ss = Number(timeOnly[3] ?? "0");
    if (hh >= 0 && hh <= 23 && mm >= 0 && mm <= 59 && ss >= 0 && ss <= 59) {
      const hhStr = String(hh).padStart(2, "0");
      const mmStr = String(mm).padStart(2, "0");
      return {
        key: `${hhStr}:${mmStr}`,
        label: `${hhStr}:${mmStr}`,
        sortTs: hh * 3600 + mm * 60 + ss,
        dayKey: null,
        fullTimestamp: trimmed,
      };
    }
  }

  const parsed = new Date(trimmed);
  if (Number.isNaN(parsed.getTime())) return null;
  const iso = parsed.toISOString();
  return {
    key: iso.slice(0, 16),
    label: new Intl.DateTimeFormat("en-GB", {
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).format(parsed),
    sortTs: parsed.getTime(),
    dayKey: iso.slice(0, 10),
    fullTimestamp: parsed.toLocaleString(),
  };
}

function buildTimeBuckets(
  calls: readonly CallSessionRecord[],
  escalations: readonly EscalationAlert[],
): TimeBucket[] {
  const callTimestamps = calls
    .map((c) => ({ call: c, ts: parseOperationalTimestamp(c.startTime) }))
    .filter((item): item is { call: CallSessionRecord; ts: ParsedTimestamp } => item.ts !== null);

  const escTimestamps = escalations
    .map((e) => ({ esc: e, ts: parseOperationalTimestamp(e.createdAt) }))
    .filter((item): item is { esc: EscalationAlert; ts: ParsedTimestamp } => item.ts !== null);

  if (callTimestamps.length === 0 && escTimestamps.length === 0) return [];

  const uniqueDays = new Set(
    [...callTimestamps, ...escTimestamps]
      .map((item) => item.ts.dayKey)
      .filter((d): d is string => d !== null),
  );
  const multiDay = uniqueDays.size > 1;

  const map = new Map<
    string,
    {
      sortTs: number;
      label: string;
      fullTimestamp: string;
      calls: number;
      completed: number;
      bookings: number;
      escalations: number;
      failedOps: number;
      latencies: number[];
    }
  >();

  const ensureBucket = (ts: ParsedTimestamp) => {
    const key = multiDay && ts.dayKey ? ts.dayKey : ts.key;
    const label =
      multiDay && ts.dayKey
        ? new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric" }).format(
            new Date(`${ts.dayKey}T00:00:00Z`),
          )
        : ts.label;
    let existing = map.get(key);
    if (!existing) {
      existing = {
        sortTs: ts.sortTs,
        label,
        fullTimestamp: ts.fullTimestamp,
        calls: 0,
        completed: 0,
        bookings: 0,
        escalations: 0,
        failedOps: 0,
        latencies: [],
      };
      map.set(key, existing);
    }
    return existing;
  };

  for (const { call, ts } of callTimestamps) {
    const b = ensureBucket(ts);
    b.calls += 1;
    if (call.callStatus === "completed") b.completed += 1;
    if (call.bookingCompleted) b.bookings += 1;
    if (typeof call.responseLatencyMs === "number") {
      b.latencies.push(call.responseLatencyMs);
    }
    for (const tc of call.toolCalls) {
      if (tc.status === "failed") {
        b.failedOps += 1;
      }
      if (call.responseLatencyMs === null && typeof tc.latencyMs === "number") {
        b.latencies.push(tc.latencyMs);
      }
    }
  }

  for (const { ts } of escTimestamps) {
    const b = ensureBucket(ts);
    b.escalations += 1;
  }

  return Array.from(map.entries())
    .sort((a, b) => a[1].sortTs - b[1].sortTs)
    .map(([key, v]) => ({
      key,
      label: v.label,
      fullTimestamp: v.fullTimestamp,
      calls: v.calls,
      completed: v.completed,
      bookings: v.bookings,
      escalations: v.escalations,
      failedOps: v.failedOps,
      avgLatencyMs:
        v.latencies.length > 0
          ? Math.round(v.latencies.reduce((s, n) => s + n, 0) / v.latencies.length)
          : null,
    }));
}

export function AnalyticsPanel({
  metrics,
  escalationCount,
  isDemoData,
  calls = [],
  escalations = [],
}: AnalyticsPanelProps) {
  const [view, setView] = useState<ChartView>("activity");
  const [hoveredKey, setHoveredKey] = useState<string | null>(null);

  const buckets = useMemo(() => buildTimeBuckets(calls, escalations), [calls, escalations]);
  const latencyBuckets = useMemo(
    () => buckets.filter((b) => b.avgLatencyMs !== null),
    [buckets],
  );

  const activeBuckets = view === "latency" ? latencyBuckets : buckets;

  const yMax = useMemo(() => {
    if (activeBuckets.length === 0) return 4;
    if (view === "latency") {
      const peak = Math.max(...activeBuckets.map((b) => b.avgLatencyMs ?? 0), 100);
      return Math.ceil(peak / 100) * 100;
    }
    if (view === "reliability") {
      const peak = Math.max(
        ...activeBuckets.map((b) => Math.max(b.escalations, b.failedOps)),
        1,
      );
      return Math.max(3, peak + 1);
    }
    const peak = Math.max(
      ...activeBuckets.map((b) => Math.max(b.calls, b.completed, b.bookings, b.escalations)),
      1,
    );
    return Math.max(3, peak + 1);
  }, [activeBuckets, view]);

  const yTicks = useMemo(() => {
    const step = yMax / 3;
    return [0, Math.round(step), Math.round(step * 2), yMax];
  }, [yMax]);

  const hoveredBucket =
    activeBuckets.find((b) => b.key === hoveredKey) ??
    activeBuckets[activeBuckets.length - 1] ??
    null;

  const summaryItems = [
    {
      label: "Total Calls",
      value: String(metrics.totalCalls),
    },
    {
      label: "Completed Patient Journeys",
      value: String(metrics.completedJourneys),
    },
    {
      label: "Booking Completion Rate",
      value:
        metrics.bookingCompletionRatePct !== null
          ? `${metrics.bookingCompletionRatePct}%`
          : "N/A",
    },
    {
      label: "Escalation Count",
      value: String(escalationCount),
    },
    {
      label: "Failed Operations",
      value: metrics.failedOperations !== null ? String(metrics.failedOperations) : "N/A",
    },
    {
      label: "Average Response Latency",
      value:
        metrics.avgResponseLatencyMs !== null
          ? `${metrics.avgResponseLatencyMs} ms`
          : "N/A",
    },
    {
      label: "Notification Outcomes (Sent / Failed)",
      value:
        metrics.notificationSentCount !== null &&
        metrics.notificationFailedCount !== null
          ? `${metrics.notificationSentCount} sent / ${metrics.notificationFailedCount} failed`
          : "N/A",
    },
  ];

  // SVG chart geometry
  const chartW = 760;
  const chartH = 284;
  const padLeft = 48;
  const padRight = 24;
  const padTop = 34;
  const padBottom = 54;
  const plotW = chartW - padLeft - padRight;
  const plotH = chartH - padTop - padBottom;

  const valueToY = (val: number) => {
    const ratio = Math.min(1, Math.max(0, val / (yMax || 1)));
    return padTop + plotH - ratio * plotH;
  };

  const yUnitLabel = view === "latency" ? "MS" : view === "reliability" ? "COUNT" : "CALLS";

  const formatBucketSubLabel = (label: string, isLatest: boolean) => {
    if (isLatest) return `${label} (Current)`;
    const match = /^(\d{2}):\d{2}$/.exec(label);
    if (!match) return label;
    const hour = Number(match[1]);
    const period =
      hour < 12 ? "Morning" : hour < 17 ? "Afternoon" : hour < 21 ? "Evening" : "Night";
    return `${label} (${period})`;
  };

  const successRatePct =
    metrics.totalCalls > 0
      ? Math.round((metrics.completedJourneys / metrics.totalCalls) * 100)
      : 0;

  const roundedTopBarPath = (x: number, y: number, w: number, h: number, radius = 6) => {
    const r = Math.max(0, Math.min(radius, w / 2, h));
    const bottom = y + h;
    return [
      `M ${x} ${bottom}`,
      `L ${x} ${y + r}`,
      `Q ${x} ${y} ${x + r} ${y}`,
      `L ${x + w - r} ${y}`,
      `Q ${x + w} ${y} ${x + w} ${y + r}`,
      `L ${x + w} ${bottom}`,
      "Z",
    ].join(" ");
  };

  return (
    <section className="panel analytics-panel" aria-label="Operational Analytics">
      <div className="panel-header analytics-header">
        <div>
          <h2 className="panel-title">
            Operational Analytics {isDemoData ? "(Demo Records)" : ""}
          </h2>
          <p className="panel-subtitle">
            Derived strictly from persisted operational records and actual timestamps.
          </p>
        </div>

        <div className="analytics-view-pills" role="group" aria-label="Analytics view">
          {(
            [
              { id: "activity", label: "Activity" },
              { id: "latency", label: "Latency" },
              { id: "reliability", label: "Reliability" },
            ] as const
          ).map((item) => (
            <button
              key={item.id}
              type="button"
              className={`analytics-view-pill ${view === item.id ? "active" : ""}`}
              onClick={() => {
                setView(item.id);
                setHoveredKey(null);
              }}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      <div className="analytics-chart-card">
        <div className="analytics-chart-top">
          <div className="analytics-legend">
            {view === "activity" && (
              <>
                <span className="legend-item">
                  <span className="legend-dot legend-dot-muted" />
                  Total Calls
                </span>
                <span className="legend-item">
                  <span className="legend-dot legend-dot-navy" />
                  Completed / Booked
                </span>
                <span className="legend-item">
                  <span className="legend-dot legend-dot-coral" />
                  Escalations
                </span>
              </>
            )}
            {view === "latency" && (
              <>
                <span className="legend-item">
                  <span className="legend-dot legend-dot-navy" />
                  Avg Latency (ms)
                </span>
                <span className="legend-item">
                  <span className="legend-dot legend-dot-coral" />
                  Peak Latency
                </span>
              </>
            )}
            {view === "reliability" && (
              <>
                <span className="legend-item">
                  <span className="legend-dot legend-dot-coral" />
                  Escalations
                </span>
                <span className="legend-item">
                  <span className="legend-dot legend-dot-navy" />
                  Failed Operations
                </span>
              </>
            )}
          </div>

          {hoveredBucket && (
            <div className="analytics-pill-tooltip" role="status">
              {view === "activity" && (
                <span>
                  {hoveredBucket.label}: {hoveredBucket.calls} calls · {hoveredBucket.completed}{" "}
                  completed · {hoveredBucket.bookings} booked · {hoveredBucket.escalations}{" "}
                  escalations
                </span>
              )}
              {view === "latency" && (
                <span>
                  {hoveredBucket.label}: {hoveredBucket.avgLatencyMs ?? "N/A"} ms avg
                </span>
              )}
              {view === "reliability" && (
                <span>
                  {hoveredBucket.label}: {hoveredBucket.escalations} escalations ·{" "}
                  {hoveredBucket.failedOps} failed ops
                </span>
              )}
            </div>
          )}
        </div>

        {activeBuckets.length === 0 ? (
          <EmptyState
            title="Insufficient timestamped telemetry"
            description={
              view === "latency"
                ? "No persisted response latency timestamps are available for the current sessions."
                : "No timestamped call or escalation records are available yet."
            }
          />
        ) : (
          <div className="analytics-svg-wrap">
            <svg
              viewBox={`0 0 ${chartW} ${chartH}`}
              className="analytics-svg"
              role="img"
              aria-label={`Operational ${view} chart`}
            >
              {/* Y-axis unit label */}
              <text
                x={padLeft - 10}
                y={padTop - 14}
                textAnchor="end"
                className="analytics-axis-unit"
              >
                {yUnitLabel}
              </text>

              {/* Horizontal dashed reference lines & integer ticks */}
              {yTicks.map((tick) => {
                const y = valueToY(tick);
                return (
                  <g key={tick}>
                    <line
                      x1={padLeft}
                      x2={chartW - padRight}
                      y1={y}
                      y2={y}
                      stroke="#E4DFD5"
                      strokeDasharray={tick === 0 ? undefined : "4 4"}
                      strokeWidth={1}
                    />
                    <text
                      x={padLeft - 10}
                      y={y + 4}
                      textAnchor="end"
                      className="analytics-axis-text"
                    >
                      {tick}
                    </text>
                  </g>
                );
              })}

              {/* Structured bars per actual timestamped bucket */}
              {activeBuckets.map((bucket, idx) => {
                const slotW = plotW / Math.max(activeBuckets.length, 1);
                const centerX = padLeft + slotW * idx + slotW / 2;
                const baseY = valueToY(0);
                const isActive = hoveredBucket?.key === bucket.key;

                const isLatest = idx === activeBuckets.length - 1;
                const renderXLabel = () => (
                  <g className="analytics-x-group">
                    <rect
                      x={centerX - 30}
                      y={chartH - 44}
                      width={60}
                      height={22}
                      rx={11}
                      fill="#FCFBF8"
                      stroke={isActive ? "#141312" : "#E4DFD5"}
                      strokeWidth={1}
                    />
                    <text
                      x={centerX}
                      y={chartH - 29}
                      textAnchor="middle"
                      className={`analytics-x-text ${isActive ? "active" : ""}`}
                    >
                      {bucket.label}
                    </text>
                    <text
                      x={centerX}
                      y={chartH - 9}
                      textAnchor="middle"
                      className="analytics-x-subtext"
                    >
                      {formatBucketSubLabel(bucket.label, isLatest)}
                    </text>
                  </g>
                );

                if (view === "latency") {
                  const val = bucket.avgLatencyMs ?? 0;
                  const yTop = valueToY(val);
                  const maxLat = Math.max(...activeBuckets.map((b) => b.avgLatencyMs ?? 0));
                  const isPeak = val === maxLat && val > 0;
                  const barW = Math.min(40, Math.max(28, Math.floor(slotW * 0.36)));
                  const barH = Math.max(0, baseY - yTop);
                  const fill = isPeak ? "#E45735" : "#0A0A0A";
                  return (
                    <g
                      key={bucket.key}
                      className="analytics-col"
                      onMouseEnter={() => setHoveredKey(bucket.key)}
                      onFocus={() => setHoveredKey(bucket.key)}
                      onClick={() => setHoveredKey(bucket.key)}
                      tabIndex={0}
                    >
                      <rect
                        x={centerX - Math.max(barW, 48) / 2}
                        y={padTop}
                        width={Math.max(barW, 48)}
                        height={plotH}
                        fill="transparent"
                      />
                      {val > 0 && barH > 0 ? (
                        <path
                          d={roundedTopBarPath(centerX - barW / 2, yTop, barW, barH, 6)}
                          fill={fill}
                          className="analytics-capsule"
                        />
                      ) : (
                        <path
                          d={roundedTopBarPath(centerX - barW / 2, baseY - 4, barW, 4, 2)}
                          fill="#ECE8DF"
                        />
                      )}
                      <text
                        x={centerX}
                        y={(val > 0 ? yTop : baseY - 4) - 7}
                        textAnchor="middle"
                        className={`analytics-bar-value ${val === 0 ? "muted" : ""}`}
                      >
                        {val}
                      </text>
                      {renderXLabel()}
                    </g>
                  );
                }

                if (view === "reliability") {
                  const gap = 10;
                  const barW = Math.min(38, Math.max(24, Math.floor((slotW - gap - 24) / 2)));
                  const escX = centerX - gap / 2 - barW;
                  const failX = centerX + gap / 2;
                  const escY = valueToY(bucket.escalations);
                  const failY = valueToY(bucket.failedOps);
                  const escH = Math.max(0, baseY - escY);
                  const failH = Math.max(0, baseY - failY);

                  return (
                    <g
                      key={bucket.key}
                      className="analytics-col"
                      onMouseEnter={() => setHoveredKey(bucket.key)}
                      onFocus={() => setHoveredKey(bucket.key)}
                      onClick={() => setHoveredKey(bucket.key)}
                      tabIndex={0}
                    >
                      <rect
                        x={centerX - (barW * 2 + gap + 16) / 2}
                        y={padTop}
                        width={barW * 2 + gap + 16}
                        height={plotH}
                        fill="transparent"
                      />
                      {/* Escalations (#E45735) */}
                      {bucket.escalations > 0 && escH > 0 ? (
                        <path
                          d={roundedTopBarPath(escX, escY, barW, escH, 6)}
                          fill="#E45735"
                          className="analytics-capsule"
                        />
                      ) : (
                        <path
                          d={roundedTopBarPath(escX, baseY - 4, barW, 4, 2)}
                          fill="#ECE8DF"
                        />
                      )}
                      <text
                        x={escX + barW / 2}
                        y={(bucket.escalations > 0 ? escY : baseY - 4) - 6}
                        textAnchor="middle"
                        className={`analytics-bar-value ${bucket.escalations === 0 ? "muted" : ""}`}
                      >
                        {bucket.escalations}
                      </text>

                      {/* Failed Operations (#0A0A0A) */}
                      {bucket.failedOps > 0 && failH > 0 ? (
                        <path
                          d={roundedTopBarPath(failX, failY, barW, failH, 6)}
                          fill="#0A0A0A"
                          className="analytics-capsule"
                        />
                      ) : (
                        <path
                          d={roundedTopBarPath(failX, baseY - 4, barW, 4, 2)}
                          fill="#ECE8DF"
                        />
                      )}
                      <text
                        x={failX + barW / 2}
                        y={(bucket.failedOps > 0 ? failY : baseY - 4) - 6}
                        textAnchor="middle"
                        className={`analytics-bar-value ${bucket.failedOps === 0 ? "muted" : ""}`}
                      >
                        {bucket.failedOps}
                      </text>
                      {renderXLabel()}
                    </g>
                  );
                }

                // Default: Activity view (Total Calls #6B7A8F, Completed/Booked #0A0A0A, Escalations #E45735)
                const gap = 10;
                const barW = Math.min(36, Math.max(20, Math.floor((slotW - gap * 2 - 24) / 3)));
                const totalGroupW = barW * 3 + gap * 2;
                const groupStart = centerX - totalGroupW / 2;
                const primaryDone = Math.max(bucket.completed, bucket.bookings);

                const series = [
                  { key: "calls", value: bucket.calls, fill: "#6B7A8F", x: groupStart },
                  {
                    key: "done",
                    value: primaryDone,
                    fill: "#0A0A0A",
                    x: groupStart + barW + gap,
                  },
                  {
                    key: "esc",
                    value: bucket.escalations,
                    fill: "#E45735",
                    x: groupStart + (barW + gap) * 2,
                  },
                ];

                return (
                  <g
                    key={bucket.key}
                    className="analytics-col"
                    onMouseEnter={() => setHoveredKey(bucket.key)}
                    onFocus={() => setHoveredKey(bucket.key)}
                    onClick={() => setHoveredKey(bucket.key)}
                    tabIndex={0}
                  >
                    <rect
                      x={groupStart - 8}
                      y={padTop}
                      width={totalGroupW + 16}
                      height={plotH}
                      fill="transparent"
                    />
                    {series.map((s) => {
                      const sY = valueToY(s.value);
                      const sH = Math.max(0, baseY - sY);
                      return (
                        <g key={s.key}>
                          {s.value > 0 && sH > 0 ? (
                            <path
                              d={roundedTopBarPath(s.x, sY, barW, sH, 6)}
                              fill={s.fill}
                              className="analytics-capsule"
                            />
                          ) : (
                            <path
                              d={roundedTopBarPath(s.x, baseY - 4, barW, 4, 2)}
                              fill="#ECE8DF"
                            />
                          )}
                          <text
                            x={s.x + barW / 2}
                            y={(s.value > 0 ? sY : baseY - 4) - 6}
                            textAnchor="middle"
                            className={`analytics-bar-value ${s.value === 0 ? "muted" : ""}`}
                          >
                            {s.value}
                          </text>
                        </g>
                      );
                    })}
                    {renderXLabel()}
                  </g>
                );
              })}
            </svg>
          </div>
        )}

        {activeBuckets.length === 1 && (
          <p className="analytics-data-note">
            Showing single-timestamp snapshot from persisted records; multi-interval trends appear as additional timestamps accumulate.
          </p>
        )}

        <div className="analytics-chart-footer">
          <span>
            Total Calls: <strong>{metrics.totalCalls}</strong>
          </span>
          <span className="analytics-footer-sep" aria-hidden="true">
            |
          </span>
          <span>
            Completed: <strong>{metrics.completedJourneys}</strong>
          </span>
          <span className="analytics-footer-sep" aria-hidden="true">
            |
          </span>
          <span>
            Escalations: <strong>{escalationCount}</strong>
          </span>
          <span className="analytics-footer-sep" aria-hidden="true">
            |
          </span>
          <span>
            Success Rate: <strong>{successRatePct}%</strong>
          </span>
        </div>
      </div>

      {/* Compact Secondary Breakdown Strip */}
      <dl className="kv-grid kv-strip analytics-summary-strip">
        {summaryItems.map((item) => (
          <div key={item.label} className="kv-box">
            <dt className="muted-text">{item.label}</dt>
            <dd className="kv-val mono">{item.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
