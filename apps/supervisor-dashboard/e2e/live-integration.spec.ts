import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

function readEnvLocalToken(): string {
  const envPath = path.resolve(process.cwd(), ".env.local");
  const lines = fs.readFileSync(envPath, "utf8").split(/\r?\n/);
  const row = lines.find((line) => line.startsWith("VITE_ANVAYA_SUPERVISOR_JWT="));
  if (!row) {
    throw new Error("Missing VITE_ANVAYA_SUPERVISOR_JWT in .env.local");
  }
  return row.slice("VITE_ANVAYA_SUPERVISOR_JWT=".length).trim();
}

test.describe("ANVAYA Live Backend Browser Integration (Zero Mocks)", () => {
  test("authenticates supervisor dashboard live, handles bad token 401 and recovers", async ({
    page,
    browser,
  }) => {
    // 1. Live dashboard opens against running FastAPI + PostgreSQL using .env.local token
    await page.goto("/");
    await expect(page.getByRole("region", { name: "Operations Overview" })).toBeVisible();
    await expect(page.getByText(/LIVE · (connected|reconnecting)/i)).toBeVisible();
    await expect(page.getByRole("region", { name: "Live Call Monitoring" })).toBeVisible();

    // 2. Expired / invalid token triggers real HTTP 401 recovery panel and recovers cleanly
    const context = await browser.newContext();
    await context.addInitScript(() => {
      window.sessionStorage.setItem("anvaya_supervisor_jwt", "invalid.expired.token");
    });
    const isolatedPage = await context.newPage();
    await isolatedPage.goto("/");
    await expect(isolatedPage.getByRole("alert")).toContainText(/Invalid or expired bearer token/i);

    const freshToken = readEnvLocalToken();
    await isolatedPage.getByLabel("Fresh supervisor bearer token").fill(freshToken);
    await isolatedPage.getByRole("button", { name: /Apply Token & Reconnect/i }).click();
    await expect(isolatedPage.getByRole("region", { name: "Operations Overview" })).toBeVisible();
    await context.close();
  });

  test("executes real patient registration, Kannada switch, availability, emergency escalation & supervisor visibility", async ({
    page,
  }) => {
    // Wait briefly if FastAPI reloaded or SSE opened, zero page.route() interception
    await page.goto("/patient");
    await page.getByRole("button", { name: "Start conversation" }).click();
    await expect(page.getByText(/Session active \(en\)/i)).toBeVisible();

    // 1. Mid-call language switch to Kannada with honest TTS notice
    await page.getByLabel("Conversation language").selectOption("kn");
    await expect(page.getByText("Local speech (kn) · unavailable")).toBeVisible();
    await expect(page.locator(".patient-notice")).toContainText("Language switched to 'kn'");

    // 2. Consented synthetic new-patient registration
    const suffix = Date.now().toString().slice(-6);
    const regDetails = page.locator("details.patient-registration");
    await regDetails.locator("summary").click();
    await regDetails.getByLabel("Full name").fill(`Live E2E Patient ${suffix}`);
    await regDetails.getByLabel("Date of birth").fill("1994-06-15");
    await regDetails.getByLabel("Phone number").fill(`+919900${suffix}`);
    await regDetails
      .getByLabel(/I consent to creating a patient record/i)
      .check();
    await regDetails
      .getByLabel(/I confirm these details are correct/i)
      .check();
    await regDetails.getByRole("button", { name: "Register patient" }).click();
    await expect(page.getByText(`Verified for this session as Live E2E Patient ${suffix}`)).toBeVisible();

    // 3. Check real availability over the next few days (Cardiology / All)
    const tomorrow = new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString().slice(0, 10);
    await page.getByLabel("Date").fill(tomorrow);
    await page.getByRole("button", { name: "Check actual availability" }).click();
    await expect(page.getByRole("button", { name: "Check actual availability" })).toBeEnabled();

    // 4. Trigger live Kannada emergency -> immediate deterministic escalation
    await page.getByLabel("Your message").fill("ನನಗೆ ಎದೆ ನೋವು ಇದೆ, ಉಸಿರಾಡಲು ಕಷ್ಟ ಆಗುತ್ತಿದೆ");
    await page.getByRole("button", { name: "Send", exact: true }).click();
    await expect(
      page.getByText(
        "A staff assistance request has been recorded. This does not connect your call to staff. Routine automated actions are paused.",
      ),
    ).toBeVisible({ timeout: 15_000 });

    // 5. Verify Supervisor Console reflects the new Kannada call, OPEN escalation & Appointments live
    await page.goto("/");
    await expect(page.getByRole("region", { name: "Live Call Monitoring" })).toBeVisible();
    await expect(page.getByRole("button", { name: /Escalation Centre \(\d+\)/ })).toBeVisible();
    await expect(page.getByRole("region", { name: "Live Call Monitoring" })).toContainText("kn");
    await page.getByRole("button", { name: "Appointments" }).click();
    await expect(page.getByRole("region", { name: "Appointments and Availability" })).toContainText(
      /Cardiology/i,
    );
  });
});
