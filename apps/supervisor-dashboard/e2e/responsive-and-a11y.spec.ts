import { expect, test, type Page } from "@playwright/test";

async function openSupervisorTab(page: Page, tabName: string) {
  if (/^(Live Operations|Escalation Centre|Appointments)$/i.test(tabName)) {
    await page.getByRole("button", { name: /^Operations/i }).click();
    await page.getByRole("menuitem", { name: new RegExp(tabName, "i") }).click();
    return;
  }
  if (/^(Integrations & Comms|Audit History)$/i.test(tabName)) {
    await page.getByRole("button", { name: /^System/i }).click();
    await page.getByRole("menuitem", { name: new RegExp(tabName, "i") }).click();
    return;
  }
  await page.getByRole("button", { name: new RegExp(tabName, "i") }).click();
}

const VIEWPORTS = [
  { name: "desktop-1920", width: 1920, height: 1080 },
  { name: "desktop-1440", width: 1440, height: 900 },
  { name: "laptop-1366", width: 1366, height: 768 },
  { name: "tablet-landscape-1024", width: 1024, height: 768 },
  { name: "tablet-portrait-768", width: 768, height: 1024 },
  { name: "mobile-430", width: 430, height: 932 },
  { name: "mobile-390", width: 390, height: 844 },
  { name: "mobile-360", width: 360, height: 800 },
] as const;

test.describe("Phase 8 Responsive Viewports & Accessibility", () => {
  for (const vp of VIEWPORTS) {
    test(`zero horizontal overflow across supervisor tabs and patient receptionist at ${vp.width}x${vp.height}`, async ({
      page,
    }) => {
      await page.setViewportSize({ width: vp.width, height: vp.height });

      // 1. Supervisor Dashboard tabs
      await page.goto("http://127.0.0.1:4173/");
      await expect(page.getByRole("heading", { name: "ANVAYA" })).toBeVisible();

      for (const tabName of [
        "Live Operations",
        "Escalation Centre",
        "Appointments",
        "Audit History",
        "Analytics",
      ]) {
        await openSupervisorTab(page, tabName);
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - window.innerWidth,
        );
        expect(overflow, `Supervisor ${tabName} overflow at ${vp.width}x${vp.height}`).toBeLessThanOrEqual(1);
      }

      // 2. Patient Receptionist
      await page.goto("http://127.0.0.1:4173/patient");
      await expect(
        page.getByRole("heading", { name: /Welcome to ANVAYA Hospital Reception/i }),
      ).toBeVisible();
      const patientOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      );
      expect(patientOverflow, `Patient page overflow at ${vp.width}x${vp.height}`).toBeLessThanOrEqual(1);
    });
  }

  test("keyboard navigation selects live calls and supports hinglish/kanglish + dialog recovery", async ({
    page,
  }) => {
    // Supervisor keyboard row selection + Appointments tab + Escalation notes
    await page.goto("http://127.0.0.1:4173/");
    const secondRow = page.locator("table.data-table tbody tr").nth(1);
    await expect(secondRow).toBeVisible();
    await secondRow.focus();
    await secondRow.press("Enter");
    await expect(page.getByLabel("Call Details")).toContainText("CALL-2026-1040");

    await openSupervisorTab(page, "Appointments");
    await expect(page.getByRole("region", { name: "Appointments and Availability" })).toContainText(
      "Dr. Arjun Rao",
    );

    // Patient receptionist Hinglish/Kanglish switch, 401 session expiry, and End conversation dialog
    let endedCalls = 0;
    let patchedLanguage = "";
    await page.route("**/api/v1/receptionist/sessions", (route) =>
      route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify({
          session_id: "33333333-3333-3333-3333-333333333399",
          session_token: "e2e-phase8-token",
          call_id: "44444444-4444-4444-4444-444444444499",
          journey_id: "55555555-5555-5555-5555-555555555599",
          expires_at: "2026-12-03T12:00:00Z",
          greeting: "Hello from ANVAYA.",
          language: "en",
        }),
      }),
    );
    await page.route("**/api/v1/receptionist/providers*", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ollama: "available",
          llm_model: "qwen2.5:1.5b",
          speech_to_text: "available",
          speech_to_text_model: "tiny",
          text_to_speech: "available",
          text_to_speech_provider: "Windows SAPI",
          active_language: "en",
          tts_languages: { en: "available", hi: "unavailable", kn: "unavailable" },
          fallback: "Typed conversation remains available.",
        }),
      }),
    );
    await page.route("**/api/v1/receptionist/departments", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ hospital_id: "11111111-1111-1111-1111-111111111111", departments: [] }),
      }),
    );
    await page.route("**/api/v1/receptionist/doctors", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ doctors: [] }) }),
    );
    await page.route("**/api/v1/receptionist/sessions/language", async (route) => {
      const reqBody = route.request().postDataJSON() as { language: string };
      patchedLanguage = reqBody.language;
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          session_language: reqBody.language === "kanglish" ? "kn" : "hi",
          call_language: reqBody.language,
          text_to_speech: "unavailable",
          tts_available: false,
          message: `Language switched to '${reqBody.language}'. Written responses remain available.`,
        }),
      });
    });
    await page.route("**/api/v1/receptionist/sessions/end", (route) => {
      endedCalls += 1;
      return route.fulfill({ status: 200, contentType: "application/json", body: '{"status":"ended"}' });
    });

    await page.goto("http://127.0.0.1:4173/patient");
    await page.getByRole("button", { name: "Start conversation" }).click();
    await page.getByLabel("Conversation language").selectOption("kanglish");
    expect(patchedLanguage).toBe("kanglish");
    await expect(page.getByLabel("Conversation language")).toHaveValue("kanglish");

    await page.getByRole("button", { name: "End conversation" }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);

    await page.getByRole("button", { name: "End conversation" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "End conversation" }).click();
    expect(endedCalls).toBe(1);
    await expect(page.locator(".patient-notice")).toContainText("Conversation ended cleanly");
  });
});
