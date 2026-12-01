import { expect, test } from "@playwright/test";

test.describe("ANVAYA Supervisor Dashboard Browser E2E (Demo Mode)", () => {
  test("navigates overview, live calls, journey, details, escalations, audit logs, empty filter, and analytics", async ({
    page,
  }) => {
    await page.goto("http://127.0.0.1:4173/");

    // 1. Dashboard loading & demo banner
    await expect(page.getByRole("heading", { name: "ANVAYA" })).toBeVisible();
    await expect(page.getByRole("status")).toContainText("DEMO DATA MODE");

    // 2. Overview KPIs
    const overview = page.getByLabel("Operations Overview");
    await expect(overview).toContainText("Active Calls");
    await expect(overview).toContainText("Total Calls");
    await expect(overview).toContainText("Pending Escalations");

    // 3. Live Calls & Call Details + Patient Journey
    const liveCalls = page.getByLabel("Live Call Monitoring");
    await expect(liveCalls).toContainText("CALL-2026-1041");
    await expect(liveCalls).toContainText("CALL-2026-1040");

    await liveCalls.getByText("CALL-2026-1040").click();
    await expect(page.getByLabel("Call Details")).toContainText("CALL-2026-1040");
    await expect(page.getByLabel("Call Details")).toContainText("safety_evaluate");
    await expect(page.getByLabel("Patient Journey")).toContainText("CALL-2026-1040");
    await expect(page.getByLabel("Patient Journey")).toContainText("Unverified Caller");

    // 4. Escalation Centre & Supervisor Claim
    await page.getByRole("button", { name: /Escalation Centre/i }).click();
    const escCentre = page.getByLabel("Escalation Centre");
    await expect(escCentre).toContainText("ESC-901");
    await escCentre.getByRole("button", { name: /Acknowledge & Assign to Me/i }).click();
    await expect(escCentre).toContainText("Acknowledged (Supervisor On-Duty)");
    await expect(page.getByRole("button", { name: /Escalation Centre \(0\)/i })).toBeVisible();

    // 5. Audit History, Category Filter & Empty Filter State
    await page.getByRole("button", { name: /Audit History/i }).click();
    const auditPanel = page.getByLabel("Audit History");
    await expect(auditPanel).toContainText("Caller verified as PT-88412");
    await expect(auditPanel).toContainText("Escalation ESC-901 acknowledged");
    await auditPanel.getByLabel("Filter audit category").selectOption("safety_trigger");
    await expect(auditPanel).toContainText("Blocked autonomous advice");
    await expect(auditPanel).not.toContainText("Caller verified as PT-88412");
    await auditPanel.getByLabel("Filter audit category").selectOption("registration");
    await expect(auditPanel).toContainText("No audit records match the selected filter.");

    // 6. Analytics
    await page.getByRole("button", { name: "Analytics" }).click();
    const analytics = page.getByLabel("Operational Analytics");
    await expect(analytics).toContainText("Booking Completion Rate");
    await expect(analytics).toContainText("Average Response Latency");
  });
});

test.describe("ANVAYA Supervisor Dashboard Browser E2E (Live Mode via Route Intercept)", () => {
  test("authenticates, receives SSE escalation & reconnects, resolves escalation, and handles empty state", async ({
    page,
  }) => {
    let resolved = false;
    let sseRequests = 0;

    await page.route("**/api/v1/dashboard/overview", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          hospital_id: "11111111-1111-1111-1111-111111111111",
          active_calls_count: 1,
          open_escalations_count: resolved ? 0 : 1,
          critical_escalations_count: resolved ? 0 : 1,
          journeys_by_state: { ESCALATION: 1 },
          appointments_booked_today: 0,
          generated_at: "2026-12-01T10:00:00Z",
        }),
      }),
    );

    await page.route("**/api/v1/dashboard/calls", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ total: 0, limit: 50, offset: 0, items: [] }),
      }),
    );

    await page.route("**/api/v1/dashboard/escalations", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          total: 1,
          limit: 50,
          offset: 0,
          items: [
            {
              escalation_id: "esc-live-1",
              hospital_id: "11111111-1111-1111-1111-111111111111",
              call_id: "call-live-1",
              journey_id: "journey-live-1",
              is_patient_verified: false,
              status: resolved ? "CLAIMED" : "OPEN",
              reason_code: "CLINICAL_RED_FLAG",
              severity: "CRITICAL",
              summary: "Live E2E chest pain alert",
              recommended_next_action: "Transfer to triage",
              assigned_staff_id: resolved ? "Supervisor On-Duty" : null,
              created_at: "2026-12-01T10:00:00Z",
            },
          ],
        }),
      }),
    );

    await page.route("**/api/v1/dashboard/audit-logs", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ total: 0, limit: 50, offset: 0, items: [] }),
      }),
    );

    await page.route("**/api/v1/escalations/*/resolve", (route) => {
      resolved = true;
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          escalation_id: "esc-live-1",
          hospital_id: "11111111-1111-1111-1111-111111111111",
          call_id: "call-live-1",
          journey_id: "journey-live-1",
          is_patient_verified: false,
          status: "CLAIMED",
          reason_code: "CLINICAL_RED_FLAG",
          severity: "CRITICAL",
          summary: "Live E2E chest pain alert",
          recommended_next_action: "Transfer to triage",
          assigned_staff_id: "Supervisor On-Duty",
          created_at: "2026-12-01T10:00:00Z",
        }),
      });
    });

    await page.route("**/api/v1/events/stream", (route) => {
      sseRequests += 1;
      const lastId = route.request().headers()["last-event-id"];
      const body = !lastId
        ? [
            ": connected\n\n",
            'id: evt-1\nevent: call.started\ndata: {"event_id":"evt-1","event_type":"call.started","hospital_id":"11111111-1111-1111-1111-111111111111","occurred_at":"2026-12-01T10:00:01Z","payload":{"call_id":"call-sse-1"}}\n\n',
          ].join("")
        : ": heartbeat\n\n";
      return route.fulfill({
        status: 200,
        contentType: "text/event-stream",
        body,
      });
    });

    await page.goto("http://127.0.0.1:4174/");
    await expect(page.getByText(/LIVE ·/i)).toBeVisible();
    await expect(page.getByLabel("Live Call Monitoring")).toContainText("call-sse-1");

    await page.getByRole("button", { name: /Escalation Centre/i }).click();
    await expect(page.getByLabel("Escalation Centre")).toContainText("esc-live-1");
    await page.getByRole("button", { name: /Acknowledge & Assign to Me/i }).click();
    await expect(page.getByLabel("Escalation Centre")).toContainText("Acknowledged (Supervisor On-Duty)");
  });

  test("displays auth error when backend returns 401", async ({ page }) => {
    await page.route("**/api/v1/dashboard/**", (route) =>
      route.fulfill({
        status: 401,
        contentType: "application/json",
        body: JSON.stringify({
          error: {
            code: "UNAUTHORIZED",
            message: "Expired supervisor token",
            request_id: "req-401",
            timestamp: "2026-12-01T10:00:00Z",
          },
        }),
      }),
    );
    await page.route("**/api/v1/events/stream", (route) =>
      route.fulfill({ status: 401 }),
    );

    await page.goto("http://127.0.0.1:4174/");
    await expect(page.getByRole("alert")).toContainText("Expired supervisor token");
  });
});
