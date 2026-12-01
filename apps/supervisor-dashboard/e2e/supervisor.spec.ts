import { expect, test } from "@playwright/test";

test.describe("ANVAYA Supervisor Dashboard Browser E2E (Demo Mode)", () => {
  test("navigates overview, live calls, journey, details, escalations, audit logs, and analytics", async ({
    page,
  }) => {
    await page.goto("/");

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

    // Select escalated call CALL-2026-1040 and verify Call Details & Patient Journey update
    await liveCalls.getByText("CALL-2026-1040").click();
    await expect(page.getByLabel("Call Details")).toContainText("CALL-2026-1040");
    await expect(page.getByLabel("Call Details")).toContainText("safety_evaluate");
    await expect(page.getByLabel("Patient Journey")).toContainText("CALL-2026-1040");
    await expect(page.getByLabel("Patient Journey")).toContainText("Unverified Caller");

    // 4. Escalation Centre & Supervisor Claim/Acknowledge
    await page.getByRole("button", { name: /Escalation Centre/i }).click();
    const escCentre = page.getByLabel("Escalation Centre");
    await expect(escCentre).toContainText("ESC-901");
    await escCentre.getByRole("button", { name: /Acknowledge & Assign to Me/i }).click();
    await expect(escCentre).toContainText("Acknowledged (Supervisor On-Duty)");
    await expect(page.getByRole("button", { name: /Escalation Centre \(0\)/i })).toBeVisible();

    // 5. Audit History & Category Filter
    await page.getByRole("button", { name: /Audit History/i }).click();
    const auditPanel = page.getByLabel("Audit History");
    await expect(auditPanel).toContainText("Caller verified as PT-88412");
    await expect(auditPanel).toContainText("Escalation ESC-901 acknowledged");
    await auditPanel.getByLabel("Filter audit category").selectOption("safety_trigger");
    await expect(auditPanel).toContainText("Blocked autonomous advice");
    await expect(auditPanel).not.toContainText("Caller verified as PT-88412");

    // 6. Analytics
    await page.getByRole("button", { name: "Analytics" }).click();
    const analytics = page.getByLabel("Operational Analytics");
    await expect(analytics).toContainText("Booking Completion Rate");
    await expect(analytics).toContainText("Average Response Latency");
  });
});

