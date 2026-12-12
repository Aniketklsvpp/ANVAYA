import { expect, test, type Page } from "@playwright/test";

async function openOperationsTab(page: Page, itemName: RegExp) {
  await page.getByRole("button", { name: /^Operations/i }).click();
  await page.getByRole("menuitem", { name: itemName }).click();
}

async function openSystemTab(page: Page, itemName: RegExp) {
  await page.getByRole("button", { name: /^System/i }).click();
  await page.getByRole("menuitem", { name: itemName }).click();
}

async function expectEscalationCount(page: Page, count: number) {
  const trigger = page.getByRole("button", { name: /^Operations/i });
  await trigger.click();
  await expect(
    page.getByRole("menuitem", { name: new RegExp(`Escalation Centre \\(${count}\\)`, "i") }),
  ).toBeVisible();
  await trigger.click();
}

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
    await openOperationsTab(page, /Escalation Centre/i);
    const escCentre = page.getByLabel("Escalation Centre");
    await expect(escCentre).toContainText("ESC-901");
    await escCentre.getByRole("button", { name: /Acknowledge & Assign to Me/i }).click();
    await expect(escCentre).toContainText("Handoff Status: CLAIMED");
    await expectEscalationCount(page, 1);

    // 5. Audit History, Category Filter & Empty Filter State
    await openSystemTab(page, /Audit History/i);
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

    // 7. Knowledge Base (Demo Mode RAG ingestion, approval & query test)
    await page.getByRole("button", { name: "Knowledge Base" }).click();
    await expect(page.getByLabel("RAG Subsystem Status")).toContainText("multilingual-e5-small");
    await page.getByPlaceholder("Ask e.g. ICU visiting hours or cashless insurance...").fill("ICU hours");
    await page.getByRole("button", { name: "Test Query" }).click();
    await expect(page.getByLabel("Test Knowledge Retrieval")).toContainText("USE_ONLY_APPROVED_SNIPPETS");
  });
});

test.describe("ANVAYA Supervisor Dashboard Browser E2E (Live Mode via Route Intercept)", () => {
  test("authenticates, receives SSE escalation & reconnects, resolves escalation, and handles empty state", async ({
    page,
  }) => {
    let escalationStatus: "OPEN" | "CLAIMED" | "RESOLVED" = "OPEN";
    let sseRequests = 0;
    let escalationSnapshotRequests = 0;
    let actionRequests = 0;
    const auditActions: string[] = [];
    let releaseClaimRequest: () => void = () => {};
    const claimResponseGate = new Promise<void>((resolve) => {
      releaseClaimRequest = resolve;
    });

    await page.route("**/api/v1/dashboard/overview", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          hospital_id: "11111111-1111-1111-1111-111111111111",
          active_calls_count: 1,
          open_escalations_count: escalationStatus === "RESOLVED" ? 0 : 1,
          critical_escalations_count: escalationStatus === "RESOLVED" ? 0 : 1,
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

    await page.route("**/api/v1/dashboard/escalations", (route) => {
      escalationSnapshotRequests += 1;
      return route.fulfill({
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
              status: escalationStatus,
              reason_code: "CLINICAL_RED_FLAG",
              severity: "CRITICAL",
              summary: "Live E2E chest pain alert",
              recommended_next_action: "Review this escalation record and contact triage through approved hospital channels.",
              assigned_staff_id:
                escalationStatus === "OPEN" ? null : "Supervisor On-Duty",
              created_at: "2026-12-01T10:00:00Z",
            },
          ],
        }),
      });
    });

    await page.route("**/api/v1/dashboard/audit-logs", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          total: auditActions.length,
          limit: 50,
          offset: 0,
          items: auditActions.map((action, index) => ({
            audit_id: `audit-${index + 1}`,
            occurred_at: "2026-12-01T10:00:00Z",
            call_id: "call-live-1",
            actor_type: "SUPERVISOR",
            action: `ESCALATION_${action}`,
            resource_type: "escalation",
          })),
        }),
      }),
    );

    await page.route("**/api/v1/escalations/*/resolve", async (route) => {
      actionRequests += 1;
      const { action } = JSON.parse(route.request().postData() ?? "{}") as {
        action: "CLAIM" | "RESOLVE";
      };
      if (action === "CLAIM" && escalationStatus === "OPEN") {
        await claimResponseGate;
        escalationStatus = "CLAIMED";
      } else if (
        action === "RESOLVE" &&
        (escalationStatus === "OPEN" || escalationStatus === "CLAIMED")
      ) {
        escalationStatus = "RESOLVED";
      } else {
        return route.fulfill({
          status: 409,
          contentType: "application/json",
          body: JSON.stringify({
            error: {
              code: "ESCALATION_CONFLICT",
              message: `Cannot ${action.toLowerCase()} escalation in status '${escalationStatus}'.`,
            },
          }),
        });
      }
      auditActions.push(action);
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          escalation_id: "esc-live-1",
          hospital_id: "11111111-1111-1111-1111-111111111111",
          call_id: "call-live-1",
          journey_id: "journey-live-1",
          is_patient_verified: false,
          status: escalationStatus,
          reason_code: "CLINICAL_RED_FLAG",
          severity: "CRITICAL",
          summary: "Live E2E chest pain alert",
          recommended_next_action: "Review this escalation record and contact triage through approved hospital channels.",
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

    await openOperationsTab(page, /Escalation Centre/i);
    const escalationCentre = page.getByLabel("Escalation Centre");
    await expect(escalationCentre).toContainText("esc-live-1");
    const claimButton = escalationCentre.getByRole("button", {
      name: /Acknowledge & Assign to Me/i,
    });
    const claimRequest = page.waitForRequest(
      (request) =>
        request.url().includes("/api/v1/escalations/") &&
        request.method() === "POST",
    );
    await claimButton.click();
    await claimRequest;
    await expect(
        escalationCentre.getByRole("button", { name: /Claiming/i }),
    ).toBeDisabled();
    await escalationCentre
        .getByRole("button", { name: /Claiming/i })
        .evaluate((button) =>
          button.dispatchEvent(
            new MouseEvent("click", { bubbles: true, cancelable: true }),
          ),
        );
    expect(actionRequests).toBe(1);
    releaseClaimRequest();
    await expect(escalationCentre).toContainText("Handoff Status: CLAIMED");
    await expectEscalationCount(page, 1);
    await expect(escalationCentre.getByRole("button", { name: /Resolve Escalation/i })).toBeVisible();
    await expect(claimButton).toHaveCount(0);
    expect(actionRequests).toBe(1);
    expect(escalationSnapshotRequests).toBeGreaterThanOrEqual(2);

    await escalationCentre.getByRole("button", { name: /Resolve Escalation/i }).click();
    await expect(escalationCentre).toContainText("Handoff Status: RESOLVED");
    await expectEscalationCount(page, 0);
    await expect(
      escalationCentre.getByRole("button", {
        name: /Acknowledge|Resolve Escalation/i,
      }),
    ).toHaveCount(0);
    expect(actionRequests).toBe(2);
    expect(escalationSnapshotRequests).toBeGreaterThanOrEqual(3);
    expect(sseRequests).toBeGreaterThanOrEqual(1);

    await openSystemTab(page, /Audit History/i);
    await expect(page.getByLabel("Audit History")).toContainText("ESCALATION_CLAIM");
    await expect(page.getByLabel("Audit History")).toContainText("ESCALATION_RESOLVE");
  });

  test("resolved escalations have no active actions and are not pending", async ({ page }) => {
    await page.route("**/api/v1/dashboard/overview", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          hospital_id: "11111111-1111-1111-1111-111111111111",
          active_calls_count: 0,
          open_escalations_count: 0,
          critical_escalations_count: 0,
          journeys_by_state: {},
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
              escalation_id: "esc-resolved",
              hospital_id: "11111111-1111-1111-1111-111111111111",
              call_id: "call-1",
              journey_id: "journey-1",
              is_patient_verified: false,
              status: "RESOLVED",
              reason_code: "CLINICAL_RED_FLAG",
              severity: "HIGH",
              summary: "Already handled escalation",
              recommended_next_action: "Closed",
              assigned_staff_id: "Supervisor On-Duty",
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
    await page.route("**/api/v1/events/stream", (route) =>
      route.fulfill({
        status: 200,
        contentType: "text/event-stream",
        body: ": connected\n\n",
      }),
    );
    await page.route("**/api/v1/escalations/*/resolve", (route) =>
      route.fulfill({ status: 500, body: "Resolved escalation must not be actionable" }),
    );

    await page.goto("http://127.0.0.1:4174/");
    await openOperationsTab(page, /Escalation Centre/i);
    const escalationCentre = page.getByLabel("Escalation Centre");
    await expect(escalationCentre).toContainText("Handoff Status: RESOLVED");
    await expectEscalationCount(page, 0);
    await expect(
      escalationCentre.getByRole("button", {
        name: /Acknowledge|Resolve Escalation/i,
      }),
    ).toHaveCount(0);
    await expect(page.getByRole("alert")).toHaveCount(0);
  });

  test("keeps a claimed escalation CLAIMED when the SSE event uses the resolved event type", async ({
    page,
  }) => {
    await page.route("**/api/v1/dashboard/overview", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          hospital_id: "11111111-1111-1111-1111-111111111111",
          active_calls_count: 0,
          open_escalations_count: 1,
          critical_escalations_count: 1,
          journeys_by_state: {},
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
              escalation_id: "esc-claimed-event",
              hospital_id: "11111111-1111-1111-1111-111111111111",
              call_id: "call-1",
              journey_id: "journey-1",
              is_patient_verified: false,
              status: "CLAIMED",
              reason_code: "CLINICAL_RED_FLAG",
              severity: "HIGH",
              summary: "Claimed escalation from SSE",
              recommended_next_action: "Route to triage",
              assigned_staff_id: "Supervisor On-Duty",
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
    await page.route("**/api/v1/events/stream", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 250));
      return route.fulfill({
        status: 200,
        contentType: "text/event-stream",
        body: [
          "id: evt-claimed\n",
          "event: escalation.resolved\n",
          `data: ${JSON.stringify({
            event_id: "evt-claimed",
            event_type: "escalation.resolved",
            hospital_id: "11111111-1111-1111-1111-111111111111",
            occurred_at: "2026-12-01T10:00:01Z",
            payload: {
              escalation_id: "esc-claimed-event",
              call_id: "call-1",
              status: "CLAIMED",
            },
          })}\n\n`,
        ].join(""),
      });
    });

    await page.goto("http://127.0.0.1:4174/");
    await openOperationsTab(page, /Escalation Centre/i);
    const escalationCentre = page.getByLabel("Escalation Centre");
    await expect(escalationCentre).toContainText("Handoff Status: CLAIMED");
    await expect(
      escalationCentre.getByRole("button", { name: /Acknowledge & Assign to Me/i }),
    ).toHaveCount(0);
    await expect(
      escalationCentre.getByRole("button", { name: /Resolve Escalation/i }),
    ).toBeVisible();
    await expectEscalationCount(page, 1);
  });

  test("reconciles stale OPEN data when the backend rejects a claim on a resolved escalation", async ({
    page,
  }) => {
    let status: "OPEN" | "RESOLVED" = "OPEN";
    let claimAttempts = 0;
    await page.route("**/api/v1/dashboard/overview", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          hospital_id: "11111111-1111-1111-1111-111111111111",
          active_calls_count: 0,
          open_escalations_count: status === "OPEN" ? 1 : 0,
          critical_escalations_count: status === "OPEN" ? 1 : 0,
          journeys_by_state: {},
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
              escalation_id: "esc-stale",
              hospital_id: "11111111-1111-1111-1111-111111111111",
              call_id: "call-1",
              journey_id: "journey-1",
              is_patient_verified: false,
              status,
              reason_code: "CLINICAL_RED_FLAG",
              severity: "HIGH",
              summary: "Stale dashboard data",
              recommended_next_action: "Route to triage",
              assigned_staff_id: status === "OPEN" ? null : "Supervisor On-Duty",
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
    await page.route("**/api/v1/events/stream", (route) =>
      route.fulfill({
        status: 200,
        contentType: "text/event-stream",
        body: ": connected\n\n",
      }),
    );
    await page.route("**/api/v1/escalations/*/resolve", async (route) => {
      claimAttempts += 1;
      status = "RESOLVED";
      return route.fulfill({
        status: 409,
        contentType: "application/json",
        body: JSON.stringify({
          error: {
            code: "ESCALATION_CONFLICT",
            message: "Cannot claim escalation in status 'RESOLVED'.",
          },
        }),
      });
    });

    await page.goto("http://127.0.0.1:4174/");
    await openOperationsTab(page, /Escalation Centre/i);
    const escalationCentre = page.getByLabel("Escalation Centre");
    await escalationCentre
      .getByRole("button", { name: /Acknowledge & Assign to Me/i })
      .click();

    await expect(page.getByRole("alert")).toContainText(
      "Cannot claim escalation in status 'RESOLVED'.",
    );
    await expect(escalationCentre).toContainText("Handoff Status: RESOLVED");
    await expect(
      escalationCentre.getByRole("button", {
        name: /Acknowledge|Resolve Escalation/i,
      }),
    ).toHaveCount(0);
    await expectEscalationCount(page, 0);
    expect(claimAttempts).toBe(1);
  });

  test("displays auth error and recovers cleanly when supervisor supplies a fresh token", async ({
    page,
  }) => {
    await page.route("**/api/v1/dashboard/overview", (route) => {
      const auth = route.request().headers()["authorization"] ?? "";
      if (auth === "Bearer fresh-supervisor-jwt") {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            hospital_id: "11111111-1111-1111-1111-111111111111",
            active_calls_count: 1,
            open_escalations_count: 0,
            critical_escalations_count: 0,
            journeys_by_state: { CALL_STARTED: 1 },
            appointments_booked_today: 0,
            generated_at: "2026-12-01T10:00:00Z",
          }),
        });
      }
      return route.fulfill({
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
      });
    });
    await page.route("**/api/v1/dashboard/calls", (route) => {
      const auth = route.request().headers()["authorization"] ?? "";
      if (auth === "Bearer fresh-supervisor-jwt") {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ total: 0, limit: 20, offset: 0, items: [] }),
        });
      }
      return route.fulfill({ status: 401 });
    });
    await page.route("**/api/v1/dashboard/escalations", (route) => {
      const auth = route.request().headers()["authorization"] ?? "";
      if (auth === "Bearer fresh-supervisor-jwt") {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ total: 0, limit: 20, offset: 0, items: [] }),
        });
      }
      return route.fulfill({ status: 401 });
    });
    await page.route("**/api/v1/dashboard/audit-logs", (route) => {
      const auth = route.request().headers()["authorization"] ?? "";
      if (auth === "Bearer fresh-supervisor-jwt") {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ total: 0, limit: 20, offset: 0, items: [] }),
        });
      }
      return route.fulfill({ status: 401 });
    });
    await page.route("**/api/v1/events/stream", (route) => {
      const auth = route.request().headers()["authorization"] ?? "";
      if (auth === "Bearer fresh-supervisor-jwt") {
        return route.fulfill({
          status: 200,
          contentType: "text/event-stream",
          body: ": connected\n\n",
        });
      }
      return route.fulfill({ status: 401 });
    });

    await page.goto("http://127.0.0.1:4174/");
    await expect(page.getByRole("alert")).toContainText("Expired supervisor token");
    await page.getByLabel("Fresh supervisor bearer token").fill("fresh-supervisor-jwt");
    await page.getByRole("button", { name: /Apply Token & Reconnect/i }).click();
    await expect(page.getByText("No call sessions recorded yet.")).toBeVisible();
    await expect(page.getByText(/LIVE · (connected|reconnecting)/i)).toBeVisible();
  });

  test("integrations and notifications tab displays readiness and supports notification retry in demo mode", async ({
    page,
  }) => {
    await page.goto("http://127.0.0.1:4173/");
    await openSystemTab(page, /Integrations & Comms/i);
    const readiness = page.getByLabel("Real-World Integrations Readiness");
    await expect(readiness).toContainText("Telephony Provider (local_sim)");
    await expect(readiness).toContainText("Telephony: Disabled");
    await expect(readiness).toContainText("LiveKit SIP Inbound: Disabled");
    await expect(readiness).toContainText("HIS / EMR Adapter (mock_his)");
    await expect(readiness).toContainText("SIP Trunk: Disabled / Not Configured");
    await expect(readiness).toContainText("LiveKit connectivity: Disabled / Unverified");
    await expect(readiness).toContainText("Live PSTN: Disabled (Needs Carrier/DID)");

    const history = page.getByLabel("Notification Delivery History");
    await expect(history).toContainText("APPOINTMENT_CONFIRMED");
    await history.getByRole("button", { name: /^Retry$/i }).click();
    await expect(history).toContainText("Mock provider: live gateway not configured.");
  });
});
