# ANVAYA — Phase 8 Frontend Audit (`docs/phase-8-frontend-audit.md`)

**Branch:** `integration/full-stack`
**Scope:** Full audit of `apps/supervisor-dashboard` covering both the **Supervisor Dashboard** (`/`) and **Patient Receptionist** (`/patient`).

---

## 1. Existing Pages and Components

### Entry & Routing
- [main.tsx](file:///c:/ANVAYA/apps/supervisor-dashboard/src/main.tsx): Path-based entry router (`window.location.pathname.startsWith("/patient")` -> `<PatientReceptionist />`, otherwise `<App />`).
- [index.html](file:///c:/ANVAYA/apps/supervisor-dashboard/index.html): Single HTML document loading Vite module entry and setting initial page title.
- [styles.css](file:///c:/ANVAYA/apps/supervisor-dashboard/src/styles.css): Single global stylesheet (~763 lines, custom CSS variables and component styles, no CSS framework).

### Supervisor Dashboard (`/`)
- [App.tsx](file:///c:/ANVAYA/apps/supervisor-dashboard/src/App.tsx): Root state container managing auth token lifecycle (`VITE_ANVAYA_SUPERVISOR_JWT` + `sessionStorage` override), REST snapshot polling/refresh, SSE real-time stream updates, tab navigation (`operations`, `escalations`, `audit`, `analytics`), escalation CLAIM/RESOLVE actions, and inline 401/403 recovery forms.
- [OverviewBar.tsx](file:///c:/ANVAYA/apps/supervisor-dashboard/src/components/OverviewBar.tsx): 7-card KPI strip displaying active calls, total calls, completed journeys, bookings, pending escalations, failed operations, and average latency.
- [LiveCallsTable.tsx](file:///c:/ANVAYA/apps/supervisor-dashboard/src/components/LiveCallsTable.tsx): Tabular list of active/completed/escalated call sessions with click selection.
- [CallDetailsPanel.tsx](file:///c:/ANVAYA/apps/supervisor-dashboard/src/components/CallDetailsPanel.tsx): Selected-call details pane with language & verification badges, extracted metadata, conversation transcript, and tool/audit action history.
- [PatientJourneyPanel.tsx](file:///c:/ANVAYA/apps/supervisor-dashboard/src/components/PatientJourneyPanel.tsx): Horizontal 9-stage journey tracker (`identification` -> `escalation`) and transition timeline.
- [EscalationCentre.tsx](file:///c:/ANVAYA/apps/supervisor-dashboard/src/components/EscalationCentre.tsx): Escalation card stack with `OPEN`/`CLAIMED`/`RESOLVED` handling and action buttons (`Acknowledge & Assign to Me`, `Resolve Escalation`).
- [AuditHistoryPanel.tsx](file:///c:/ANVAYA/apps/supervisor-dashboard/src/components/AuditHistoryPanel.tsx): Audit log table with category filter dropdown (`all` + 9 categories).
- [AnalyticsPanel.tsx](file:///c:/ANVAYA/apps/supervisor-dashboard/src/components/AnalyticsPanel.tsx): Summary table computing rates strictly from actual records (`N/A` when absent in live snapshots).

### Patient Receptionist (`/patient`)
- [PatientReceptionist.tsx](file:///c:/ANVAYA/apps/supervisor-dashboard/src/PatientReceptionist.tsx): Monolithic 734-line client handling session start, provider readiness checks, language switching, microphone MediaRecorder audio capture (`/speech/transcribe`), local SAPI TTS playback (`/speech/synthesize`), text turns (`/turns`), returning-patient lookup & OTP verification (`/demo-code` in dev mode), consented new-patient registration, department/date slot availability lookup, explicit-confirmation booking, booked appointment list, and human assistance escalation.

### API Clients, Types & Tests
- [client.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/api/client.ts), [liveAdapter.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/api/liveAdapter.ts), [mockAdapter.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/api/mockAdapter.ts), [sseClient.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/api/sseClient.ts), [schema.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/api/generated/schema.ts), [metrics.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/utils/metrics.ts), [supervisor.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/types/supervisor.ts).
- Tests: [metrics.test.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/utils/__tests__/metrics.test.ts), [liveAdapter.test.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/api/__tests__/liveAdapter.test.ts), [sseClient.test.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/api/__tests__/sseClient.test.ts), [supervisor.spec.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/e2e/supervisor.spec.ts), [patient-receptionist.spec.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/e2e/patient-receptionist.spec.ts), [live-integration.spec.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/e2e/live-integration.spec.ts).

---

## 2. Existing Design Inconsistencies

1. **Fragmented Topbars:** Supervisor uses `.topbar` + `.brand`, while `/patient` uses `.patient-topbar` with different spacing, padding math (`max(24px, ...)`), and link colors.
2. **Hardcoded Colors & Inline Styles:** Components mix CSS variables (`--accent`, `--danger`) with raw hexes and inline `style={{ ... }}` objects (`#fca5a5`, `#fffbfb`, `#0b2545`, `#86efac`, `#f1f5f9`) in `EscalationCentre.tsx`, `PatientJourneyPanel.tsx`, `CallDetailsPanel.tsx`, `AuditHistoryPanel.tsx`, and `PatientReceptionist.tsx`.
3. **Inconsistent Card/Alert/Button Primitives:** Warnings, errors, notices, and confirmations use ad-hoc classes (`.demo-banner`, `.patient-notice`, `.patient-error`, `.auth-recovery-panel`, inline alert styling) rather than shared `Alert`, `Badge`, `Button`, `Panel`, and `Dialog` primitives.
4. **No Unified Typography / Focus / Elevation Tokens:** Missing standardized `:focus-visible` rings, elevation shadow levels, border radius hierarchy, and semantic status icons paired with text labels.
5. **Unstyled Controls vs Styled Controls:** Native selects in `AuditHistoryPanel.tsx` use inline CSS while Patient forms use `.patient-form select` rules.

---

## 3. UX Problems

1. **Supervisor Operations:**
   - Displays raw full-length UUIDs (`Hospital ID`, `Branch ID`, `Call ID`) and raw unformatted UTC ISO timestamps (`2026-12-02T...`) in tables and headers, hurting scannability.
   - Missing live filters/search on **Live Call Monitoring** (All / Active / Escalated / Completed + search) and **Escalation Centre** (Pending vs Resolved toggle, sorting `OPEN` + `CRITICAL` first).
   - No manual refresh button or last-synced timestamp indicator to confirm stream freshness alongside SSE state.
   - `Resolve Escalation` fires immediately on click with hardcoded notes (`"Handled and routed via Supervisor Console"`) and no confirmation step or ability to enter optional handoff notes/staff name.
   - No dedicated **Appointments & Availability** view showing doctors, specialties, live open slots from `/departments`, `/doctors`, `/appointments/availability`, and today's confirmed booking count from `/dashboard/overview` / active call bookings.
2. **Patient Receptionist (`/patient`):**
   - Language selector only includes `en`, `hi`, `kn`; backend-supported `hinglish` and `kanglish` are missing from the UI selector.
   - Single `busy` string disables typing/actions even during non-blocking TTS audio playback, and there is no explicit multi-state voice indicator (`Ready`, `Requesting mic`, `Listening`, `Transcribing`, `Speaking`, `Waiting`, `Error`, `Disconnected/Expired`), nor a **Stop audio** control when ANVAYA is speaking.
   - No explicit **End conversation** action (`POST /receptionist/sessions/end`) or clear session-expired recovery prompt (`Start new conversation`) on timeout/401.
   - Missing clear visual **Booking Progress** tracker showing current step (`1. Request` -> `2. Verify Identity` -> `3. Choose Slot` -> `4. Confirm & Book` -> `5. Confirmed`) alongside doctor filter & time-of-day display.
   - Emergency escalation shows a small status line beneath the human-help button rather than a calm, unmistakable banner explaining that staff have been requested and routine actions are paused.
   - Messages list does not auto-scroll on new replies, nor distinguish system/escalation notices clearly from standard assistant turns.

---

## 4. Responsive Issues (1920x1080 down to 360x800)

1. **Table Horizontal Overflow (`<= 768px` / `<= 430px`):** `.data-table` renders directly inside `.panel` in `LiveCallsTable.tsx`, `CallDetailsPanel.tsx`, `AuditHistoryPanel.tsx`, and `AnalyticsPanel.tsx` with no `.table-scroll` container or responsive compact layout, causing horizontal page overflow on `768x1024`, `430x932`, `390x844`, and `360x800`.
2. **Mobile Input Min-Width Overflow (`<= 430px`):** `.auth-recovery-controls input` sets `min-width: 280px`, and `.patient-booking-search label` sets `min-width: 180px`, risking overflow inside padded mobile panels at `360px`.
3. **Topbar & Nav Tabs Clipping/Crowding (`360px`–`430px`):** `.topbar` and `.patient-topbar` do not wrap cleanly on narrow viewports, and `.nav-tabs` needs horizontal scroll/wrap without clipping.
4. **Tablet Two-Column Compression (`768x1024`):** `.patient-columns` breaks at `800px` (`grid-template-columns: minmax(0, 1.15fr) minmax(320px, 0.85fr)`), leaving a tight `320px` sidebar right above `800px`; raising the column stack breakpoint to `960px` creates balanced tablet readability.

---

## 5. Accessibility Issues

1. **Keyboard Navigation Gaps:** `<tr className="clickable">` in `LiveCallsTable.tsx` has an `onClick` handler only—no `tabIndex={0}`, `onKeyDown` (`Enter`/`Space`), or `aria-selected`, making call inspection inaccessible by keyboard.
2. **Missing Focus Visible Outlines:** No consistent `:focus-visible` indicator across buttons, links, inputs, selects, summary disclosures, and table rows.
3. **ARIA Landmarks & Tab Semantics:** `.nav-tabs` uses plain `<button>` elements without `role="tablist"`, `role="tab"`, `aria-selected`, or panel `aria-labelledby`. Tables omit `<th scope="col">`.
4. **Color-Only Status Reliance:** Badges (`badge-ok`, `badge-warn`, `badge-danger`, `badge-neutral`) communicate state mostly via color rather than pairing clear icon indicators + uppercase/explicit state labels.
5. **Missing Reduced Motion Media Query:** Future voice/live status indicators must respect `@media (prefers-reduced-motion: reduce)`.
6. **Confirmations & Focus Traps:** Destructive/critical escalation resolution lacks an accessible `role="dialog"` / `aria-modal="true"` confirmation dialog with Escape-key closing and focus management.

---

## 6. Missing Interaction States

- **Skeleton loaders** instead of single-line text during initial dashboard fetch or manual refresh.
- **Toast feedback** confirming escalation claim/resolution, session end, or language switch without cluttering layout.
- **Offline / backend unreachable handling** (`navigator.onLine` / fetch network error retry CTA on both dashboards without losing patient draft state).
- **Session-expired recovery** cleanly offering one-click restart in `/patient` when JWT expires.
- **Explicit speech playback & mic permission guidance states** (`Requesting mic permission`, `Listening`, `Transcribing`, `Speaking` with audio stop control, and truthful `TTS unavailable` fallback).

---

## 7. Broken or Confusing Workflows

1. `PatientReceptionist.tsx` limits language options to `en | hi | kn` even though backend `PATCH /receptionist/sessions/language`, `POST /receptionist/turns`, and `CallSession.language` support `hinglish` and `kanglish`.
2. Supervisor `CallDetailsPanel` and `LiveCallsTable` display truncated/raw backend strings (`hospital_id` UUID instead of readable label where needed, ISO timestamps without local time formatting).
3. Escalation resolution cannot collect supervisor resolution notes or confirm clinical handoff completion before marking `RESOLVED`.
4. Supervisors lack a live read-only **Appointments & Availability** screen backed by `/departments`, `/doctors`, and `/appointments/availability` alongside call-linked bookings.

---

## 8. Components Worth Reusing

- [liveAdapter.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/api/liveAdapter.ts) & [sseClient.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/api/sseClient.ts): Solid OpenAPI-typed REST + SSE reconnection engine with `Last-Event-ID`.
- [mockAdapter.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/api/mockAdapter.ts): Reliable synthetic fixture provider matching interfaces cleanly.
- [metrics.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/utils/metrics.ts): Pure metrics computation honoring `null` -> `"N/A"` honesty rules.
- Generated OpenAPI types in [schema.ts](file:///c:/ANVAYA/apps/supervisor-dashboard/src/api/generated/schema.ts).

---

## 9. Components Requiring Improvement

- **Global Styling (`styles.css`):** Refactor around unified design tokens, focus rings, button/badge/alert/table/dialog primitives, and responsive rules (`360px` to `1920px`).
- **`App.tsx` & Operational Panels (`OverviewBar`, `LiveCallsTable`, `CallDetailsPanel`, `PatientJourneyPanel`, `EscalationCentre`, `AuditHistoryPanel`, `AnalyticsPanel`):** Add unified header/nav shell, readable date/ref formatting, filtering, keyboard-accessible table rows, last-updated indicator + manual refresh, confirmation dialog with notes for resolving escalations, toast feedback, skeleton loaders, and a read-only **Appointments & Availability** tab backed by real OpenAPI endpoints.
- **`PatientReceptionist.tsx`:** Modularize where helpful into clean sections using shared UI primitives, add `hinglish` and `kanglish` selector support synced to persisted backend `call_language`/`session_language`, explicit multi-state voice UX (`mic permission` / `listening` / `processing` / `speaking` / `waiting` / `error` / `expired`), calm prominent emergency banner, booking stage progress indicator, inline End Session & Session Expired recovery, and mobile-first ergonomics without breaking existing security rules or Playwright selectors.

---

## 10. Prioritized Implementation Plan

1. **Phase B — Design System Foundation (`docs/phase-8-design-system.md` + `src/components/ui/` + `src/styles.css` tokens):** Standardize CSS design tokens, unified SVG icon set (`Icons.tsx`), `AppShellHeader`, `StatusBadge`, `AlertBanner`, `ConfirmDialog`, `ToastRegion`, `SkeletonPanel`, and responsive `.table-scroll` containers.
2. **Phase C — Supervisor Dashboard Polish:** Upgrade `OverviewBar`, `LiveCallsTable` (filters + keyboard rows + formatted times/refs), `CallDetailsPanel`, `PatientJourneyPanel`, `EscalationCentre` (priority sorting + visual severity hierarchy + Resolve modal with notes), `AuditHistoryPanel`, `AnalyticsPanel`, and add `AppointmentsPanel` querying real `/departments`, `/doctors`, and `/appointments/availability` (best-effort optional call in live mode so existing mocked E2E routes stay green).
3. **Phase D — Patient Receptionist Polish:** Add `hinglish` + `kanglish` language support synced with backend persisted state, explicit voice & audio state machine (preserving honest SAPI `hi`/`kn` unavailability), guided booking progression indicator, enhanced returning-patient OTP & consented registration UX, session end + expiry recovery, calm prominent emergency handoff banner, and offline retry handling.
4. **Phase E — Responsive & Accessibility Pass:** Audit & refine CSS & ARIA across `1920x1080`, `1440x900`, `1366x768`, `1024x768`, `768x1024`, `430x932`, `390x844`, and `360x800` via automated Playwright viewport + horizontal-overflow assertions.
5. **Phase F — Full Regression, Demo Checklist & Final Report:** Run backend tests, lint/tsc/build, Vitest, mocked E2E, live E2E, viewport checks, and write `docs/phase-8-demo-checklist.md` and `docs/phase-8-final-report.md`.
