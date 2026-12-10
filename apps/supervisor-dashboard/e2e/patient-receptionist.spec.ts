import { expect, test } from "@playwright/test";

test("patient can request availability and must explicitly confirm before booking", async ({
  page,
}) => {
  let bookingRequests = 0;
  const slot = {
    slot_id: "88888888-8888-8888-8888-888888888801",
    doctor_id: "99999999-9999-9999-9999-999999999901",
    doctor_name: "Dr. Rao",
    department_id: "22222222-2222-2222-2222-222222222201",
    branch_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
    start_time: "2026-12-01T04:30:00Z",
    end_time: "2026-12-01T04:50:00Z",
    local_date: "2026-12-01",
    local_start_time: "10:00",
    consultation_type: "IN_PERSON",
    available: true,
  };

  await page.route("**/api/v1/receptionist/sessions", (route) =>
    route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        session_id: "33333333-3333-3333-3333-333333333301",
        session_token: "local-e2e-session-token",
        call_id: "44444444-4444-4444-4444-444444444401",
        journey_id: "55555555-5555-5555-5555-555555555501",
        expires_at: "2026-12-01T05:00:00Z",
        greeting: "Hello from ANVAYA.",
      }),
    }),
  );
  await page.route("**/api/v1/receptionist/providers", (route) =>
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
        fallback: "Typed conversation remains available.",
      }),
    }),
  );
  await page.route("**/api/v1/receptionist/departments", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        hospital_id: "11111111-1111-1111-1111-111111111111",
        departments: [
          {
            department_id: slot.department_id,
            hospital_id: "11111111-1111-1111-1111-111111111111",
            branch_id: slot.branch_id,
            name: "Cardiology",
            code: "CARD",
            description: "",
            floor_location: "",
          },
        ],
      }),
    }),
  );
  await page.route("**/api/v1/receptionist/turns", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        intent: "BOOK_APPOINTMENT",
        patient_type: "NEW",
        department: "Cardiology",
        preferred_date: "2026-12-01",
        assistant_reply: "Dr. Rao is available. Select a slot and confirm it before I book.",
        llm_mode: "RULE_BASED_FALLBACK",
        availability_slots: [slot],
        escalated: false,
        escalation_id: null,
      }),
    }),
  );
  await page.route("**/api/v1/receptionist/patients/register", (route) =>
    route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        registered: true,
        display_name: "Demo Patient",
        message: "Registration complete.",
      }),
    }),
  );
  await page.route("**/api/v1/receptionist/appointments", (route) => {
    bookingRequests += 1;
    return route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        appointment_id: "66666666-6666-6666-6666-666666666601",
        booking_reference: "ANV-E2E-001",
        doctor_name: "Dr. Rao",
        department_name: "Cardiology",
        start_time: slot.start_time,
        status: "CONFIRMED",
        preparation_instructions: [],
        notifications: [
          {
            template_code: "APPOINTMENT_CONFIRMED",
            status: "FAILED",
            channel: "SMS",
            message: "No external SMS was sent; a provider is not configured.",
          },
        ],
      }),
    });
  });

  await page.goto("http://127.0.0.1:4173/patient");
  await page.getByRole("button", { name: "Start conversation" }).click();
  await page.getByLabel("Your message").fill("Book a cardiology appointment tomorrow");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByText("Dr. Rao is available.", { exact: false })).toBeVisible();
  await expect(page.getByText("Dr. Rao", { exact: true })).toBeVisible();

  const slotOption = page.getByRole("radio", { name: /Dr\. Rao/ });
  await expect(slotOption).toBeDisabled();
  await expect(page.getByRole("button", { name: "Confirm and book" })).toHaveCount(0);
  expect(bookingRequests).toBe(0);

  await page.getByText("New patient? Register with consent").click();
  await page.getByLabel("Full name").fill("Demo Patient");
  await page.getByLabel("Date of birth").fill("1994-06-15");
  await page.locator(".patient-registration").getByLabel("Phone number").fill("+919876543210");
  await page.getByLabel(/I consent to creating a patient record/).check();
  await page.getByLabel(/I confirm these details are correct/).check();
  await page.getByRole("button", { name: "Register patient" }).click();
  await expect(page.getByText("Verified · Demo Patient")).toBeVisible();

  await slotOption.check();
  const confirmation = page.getByLabel(/I explicitly confirm that ANVAYA should book/);
  await expect(page.getByRole("button", { name: "Confirm and book" })).toBeDisabled();
  await confirmation.check();
  await page.getByRole("button", { name: "Confirm and book" }).click();

  await expect(page.getByText("Appointment confirmed · ANV-E2E-001")).toBeVisible();
  await expect(
    page.getByText("No external SMS was sent; a provider is not configured."),
  ).toBeVisible();
  expect(bookingRequests).toBe(1);
});

test("patient can switch language to Kannada mid-call with honest TTS status", async ({ page }) => {
  let turnPayloadLanguage: string | undefined;

  await page.route("**/api/v1/receptionist/sessions", (route) =>
    route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        session_id: "33333333-3333-3333-3333-333333333302",
        session_token: "local-e2e-session-token-2",
        call_id: "44444444-4444-4444-4444-444444444402",
        journey_id: "55555555-5555-5555-5555-555555555502",
        expires_at: "2026-12-03T05:00:00Z",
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
      body: JSON.stringify({
        hospital_id: "11111111-1111-1111-1111-111111111111",
        departments: [],
      }),
    }),
  );
  await page.route("**/api/v1/receptionist/sessions/language", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        session_language: "kn",
        text_to_speech: "unavailable",
        tts_available: false,
        message: "Language switched to 'kn'. No Windows SAPI voice is installed for 'kn'.",
      }),
    }),
  );
  await page.route("**/api/v1/receptionist/turns", async (route) => {
    const body = route.request().postDataJSON() as { language?: string };
    turnPayloadLanguage = body.language;
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        intent: "GENERAL",
        patient_type: "UNKNOWN",
        department: null,
        preferred_date: null,
        assistant_reply: "ನಮಸ್ಕಾರ, ನಾನು ಸಹಾಯ ಮಾಡಬಲ್ಲೆ.",
        llm_mode: "RULE_BASED_FALLBACK",
        availability_slots: [],
        escalated: false,
        escalation_id: null,
        session_language: "kn",
        detected_language: "kn",
      }),
    });
  });

  await page.goto("http://127.0.0.1:4173/patient");
  await page.getByRole("button", { name: "Start conversation" }).click();
  await page.getByLabel("Conversation language").selectOption("kn");
  await expect(page.getByText("Local speech (kn) · unavailable")).toBeVisible();
  await expect(
    page.locator(".patient-notice"),
  ).toContainText("Language switched to 'kn'");
  await expect(page.locator(".patient-error")).toHaveCount(0);

  await page.getByLabel("Your message").fill("ನಮಸ್ಕಾರ");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByText("ನಮಸ್ಕಾರ, ನಾನು ಸಹಾಯ ಮಾಡಬಲ್ಲೆ.")).toBeVisible();
  expect(turnPayloadLanguage).toBe("kn");
});

test("escalation notice distinguishes a recorded request from a phone transfer", async ({ page }) => {
  await page.route("**/api/v1/receptionist/sessions", (route) =>
    route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        session_id: "33333333-3333-3333-3333-333333333303",
        session_token: "local-e2e-session-token-3",
        call_id: "44444444-4444-4444-4444-444444444403",
        journey_id: "55555555-5555-5555-5555-555555555503",
        expires_at: "2026-12-03T05:00:00Z",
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
        fallback: "Typed conversation remains available.",
      }),
    }),
  );
  await page.route("**/api/v1/receptionist/departments", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        hospital_id: "11111111-1111-1111-1111-111111111111",
        departments: [],
      }),
    }),
  );
  await page.route("**/api/v1/receptionist/turns", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        intent: "HUMAN_HELP",
        patient_type: "UNKNOWN",
        department: null,
        preferred_date: null,
        assistant_reply:
          "A request for staff assistance has been recorded. This does not connect your call to staff.",
        llm_mode: "RULE_BASED_FALLBACK",
        availability_slots: [],
        escalated: true,
        escalation_id: "77777777-7777-7777-7777-777777777777",
      }),
    }),
  );

  await page.goto("http://127.0.0.1:4173/patient");
  await page.getByRole("button", { name: "Start conversation" }).click();
  await page.getByLabel("Your message").fill("I need help from hospital staff.");
  await page.getByRole("button", { name: "Send", exact: true }).click();

  const escalationNotice = page.getByRole("region", { name: "Emergency Escalation Status" });
  await expect(escalationNotice).toContainText("A staff assistance request has been recorded.");
  await expect(escalationNotice).toContainText("This does not connect your call to staff.");
  await expect(escalationNotice).not.toContainText("notified");
  await expect(escalationNotice).not.toContainText("transfer");
});
