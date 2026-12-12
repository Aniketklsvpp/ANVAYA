import { describe, expect, it } from "vitest";
import {
  applyCallContractEvent,
  BackendApiError,
  LiveSupervisorAdapter,
} from "../liveAdapter";
import type { CallSessionRecord, ContractRealtimeEvent } from "../../types/supervisor";

describe("LiveSupervisorAdapter", () => {
  it("applies verification, appointment, and actual transfer events to the right call", () => {
    const call: CallSessionRecord = {
      callRef: "call-1",
      hospitalName: "hospital-1",
      branchName: "branch-1",
      startTime: "2026-12-01T10:00:00Z",
      durationSeconds: 30,
      language: "en",
      conversationStatus: "ACTIVE",
      currentJourneyStage: "identification",
      currentOperation: "CALL_STARTED",
      callStatus: "active",
      patientVerified: false,
      responseLatencyMs: null,
      extractedInfo: {},
      journeyHistory: [],
      transcript: [],
      toolCalls: [],
      bookingCompleted: false,
    };
    const event = (
      event_type: ContractRealtimeEvent["event_type"],
      payload: Record<string, unknown>,
    ): ContractRealtimeEvent => ({
      event_id: "event-1",
      event_type,
      hospital_id: "hospital-1",
      occurred_at: "2026-12-01T10:01:00Z",
      payload: { call_id: "call-1", ...payload },
    });

    const verified = applyCallContractEvent(
      call,
      event("patient.verified", { journey_state: "APPOINTMENT_CONFIRMED" }),
    );
    expect(verified.patientVerified).toBe(true);
    expect(verified.currentJourneyStage).toBe("appointment");

    const booked = applyCallContractEvent(
      verified,
      event("appointment.booked", { appointment_id: "appointment-1" }),
    );
    expect(booked.bookingCompleted).toBe(true);

    const cancelled = applyCallContractEvent(
      booked,
      event("appointment.cancelled", { appointment_id: "appointment-1" }),
    );
    expect(cancelled.bookingCompleted).toBe(false);
    expect(cancelled.currentJourneyStage).toBe("appointment");

    const transferred = applyCallContractEvent(
      call,
      event("call.ended", { status: "TRANSFERRED" }),
    );
    expect(transferred.callStatus).toBe("transferred");
    expect(transferred.conversationStatus).toBe("TRANSFERRED");

    const unrelated = applyCallContractEvent(
      call,
      { ...event("patient.verified", {}), payload: { call_id: "call-2" } },
    );
    expect(unrelated).toBe(call);
  });

  it("fails clearly when live configuration is missing", () => {
    expect(
      () =>
        new LiveSupervisorAdapter({
          baseUrl: "",
          token: "",
          hospitalId: "",
        }),
    ).toThrow(BackendApiError);
  });

  it("fetches snapshots with tenant headers and never falls back to demo data on error", async () => {
    const seenAuth: string[] = [];
    const mockFetch: typeof fetch = async (input) => {
      const req = input as Request;
      seenAuth.push(req.headers.get("Authorization") ?? "");
      return new Response(
        JSON.stringify({
          error: {
            code: "UNAUTHORIZED",
            message: "Invalid supervisor token",
            request_id: "req-1",
            timestamp: "2026-12-01T00:00:00Z",
          },
        }),
        { status: 401, headers: { "Content-Type": "application/json" } },
      );
    };

    const adapter = new LiveSupervisorAdapter({
      baseUrl: "http://localhost:8000/api/v1",
      token: "sup-jwt",
      hospitalId: "11111111-1111-1111-1111-111111111111",
      fetchImpl: mockFetch,
    });

    await expect(adapter.fetchSnapshot()).rejects.toThrow("Invalid supervisor token");
    expect(seenAuth[0]).toBe("Bearer sup-jwt");
  });

  it("preserves escalation lifecycle statuses and the backend pending count", async () => {
    const statuses = ["OPEN", "CLAIMED", "RESOLVED", "CLOSED"] as const;
    const mockFetch: typeof fetch = async (input) => {
      const req = input as Request;
      const path = new URL(req.url).pathname;
      if (path.endsWith("/dashboard/overview")) {
        return Response.json({
          active_calls_count: 0,
          open_escalations_count: 2,
          critical_escalations_count: 0,
          journeys_by_state: {},
          appointments_booked_today: 0,
          generated_at: "2026-12-01T10:00:00Z",
        });
      }
      if (path.endsWith("/dashboard/escalations")) {
        return Response.json({
          total: statuses.length,
          limit: 50,
          offset: 0,
          items: statuses.map((status) => ({
            escalation_id: `esc-${status.toLowerCase()}`,
            hospital_id: "11111111-1111-1111-1111-111111111111",
            call_id: "call-1",
            journey_id: "journey-1",
            is_patient_verified: false,
            patient_id: null,
            status,
            reason_code: "CLINICAL_RED_FLAG",
            severity: "HIGH",
            summary: "Escalation lifecycle test",
            recommended_next_action: "Route to triage",
            assigned_staff_id: null,
            created_at: "2026-12-01T10:00:00Z",
          })),
        });
      }
      if (path.endsWith("/dashboard/calls")) {
        return Response.json({ total: 0, limit: 50, offset: 0, items: [] });
      }
      if (path.endsWith("/dashboard/audit-logs")) {
        return Response.json({ total: 0, limit: 50, offset: 0, items: [] });
      }
      throw new Error(`Unexpected request: ${req.url}`);
    };

    const adapter = new LiveSupervisorAdapter({
      baseUrl: "http://localhost:8000/api/v1",
      token: "sup-jwt",
      hospitalId: "11111111-1111-1111-1111-111111111111",
      fetchImpl: mockFetch,
    });

    const snapshot = await adapter.fetchSnapshot();
    expect(snapshot.escalations.map((item) => item.status)).toEqual(statuses);
    expect(snapshot.overview?.openEscalationsCount).toBe(2);
  });

  it("sends CLAIM and RESOLVE escalation actions cleanly", async () => {
    const requests: Array<{ url: string; body: string }> = [];
    const mockFetch: typeof fetch = async (input) => {
      const req = input as Request;
      requests.push({ url: req.url, body: await req.text() });
      return new Response(JSON.stringify({ escalation_id: "esc-1", status: "RESOLVED" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    };

    const adapter = new LiveSupervisorAdapter({
      baseUrl: "http://localhost:8000/api/v1",
      token: "sup-jwt",
      hospitalId: "11111111-1111-1111-1111-111111111111",
      fetchImpl: mockFetch,
    });

    await adapter.acknowledgeEscalation("esc-1", "Dr. Supervisor");
    await adapter.resolveEscalation("esc-1", "Dr. Supervisor", "Handled by triage");

    expect(JSON.parse(requests[0].body)).toEqual({
      action: "CLAIM",
      staff_id: "Dr. Supervisor",
    });
    expect(JSON.parse(requests[1].body)).toEqual({
      action: "RESOLVE",
      staff_id: "Dr. Supervisor",
      resolution_notes: "Handled by triage",
    });
  });

  it("preserves Kannada/Kanglish language, computes call duration, and hydrates call details", async () => {
    const mockFetch: typeof fetch = async (input) => {
      const req = input as Request;
      const url = new URL(req.url);
      if (url.pathname.endsWith("/dashboard/overview")) {
        return Response.json({
          hospital_id: "11111111-1111-1111-1111-111111111111",
          active_calls_count: 0,
          open_escalations_count: 0,
          critical_escalations_count: 0,
          journeys_by_state: { APPOINTMENT_CONFIRMED: 1 },
          appointments_booked_today: 1,
          generated_at: "2026-12-01T10:05:00Z",
        });
      }
      if (url.pathname.endsWith("/dashboard/calls")) {
        return Response.json({
          total: 2,
          limit: 20,
          offset: 0,
          items: [
            {
              call_id: "call-kn-1",
              branch_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
              status: "ENDED",
              journey_id: "journey-kn-1",
              journey_state: "ESCALATION",
              intent: "BOOK_APPOINTMENT",
              is_patient_verified: true,
              language: "kn",
              has_open_escalation: false,
              started_at: "2026-12-01T10:00:00Z",
              ended_at: "2026-12-01T10:02:05Z",
            },
            {
              call_id: "call-kang-2",
              branch_id: null,
              status: "COMPLETED",
              journey_id: "journey-kang-2",
              journey_state: "CALL_STARTED",
              intent: null,
              is_patient_verified: false,
              language: "kanglish",
              has_open_escalation: false,
              started_at: "2026-12-01T10:00:00Z",
              ended_at: "2026-12-01T10:00:30Z",
            },
            {
              call_id: "call-transfer-3",
              branch_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
              status: "TRANSFERRED",
              journey_id: "journey-transfer-3",
              journey_state: "ESCALATION",
              intent: "HUMAN_HELP",
              is_patient_verified: false,
              language: "en",
              has_open_escalation: true,
              started_at: "2026-12-01T10:00:00Z",
              ended_at: "2026-12-01T10:00:30Z",
            },
          ],
        });
      }
      if (url.pathname.endsWith("/dashboard/escalations")) {
        return Response.json({ total: 0, limit: 20, offset: 0, items: [] });
      }
      if (url.pathname.endsWith("/dashboard/audit-logs")) {
        return Response.json({
          total: 1,
          limit: 20,
          offset: 0,
          items: [
            {
              audit_id: "aud-1",
              hospital_id: "11111111-1111-1111-1111-111111111111",
              call_id: "call-kn-1",
              actor_type: "VOICE_AGENT",
              actor_id: "local-receptionist",
              action: "APPOINTMENT_BOOKED",
              resource_type: "appointment",
              resource_id: "appt-1",
              metadata: {},
              occurred_at: "2026-12-01T10:01:30Z",
            },
          ],
        });
      }
      if (url.pathname.endsWith("/calls/call-kn-1")) {
        return Response.json({
          call_id: "call-kn-1",
          hospital_id: "11111111-1111-1111-1111-111111111111",
          branch_id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
          external_call_sid: "WEB-123",
          status: "ACTIVE",
          journey_id: "journey-kn-1",
          journey_state: "APPOINTMENT_CONFIRMED",
          is_patient_verified: true,
          verified_patient_id: null,
          language: "kanglish",
          started_at: "2026-12-01T10:00:00Z",
          ended_at: null,
        });
      }
      if (url.pathname.endsWith("/journeys/journey-kn-1/history")) {
        return Response.json({
          journey_id: "journey-kn-1",
          transitions: [
            {
              transition_id: "tr-1",
              call_id: "call-kn-1",
              from_state: "CALL_STARTED",
              to_state: "APPOINTMENT_CONFIRMED",
              actor_type: "VOICE_AGENT",
              actor_id: "local-receptionist",
              reason: "Confirmed slot",
              occurred_at: "2026-12-01T10:01:30Z",
            },
          ],
        });
      }
      throw new Error(`Unexpected request: ${req.url}`);
    };

    const adapter = new LiveSupervisorAdapter({
      baseUrl: "http://localhost:8000/api/v1",
      token: "sup-jwt",
      hospitalId: "11111111-1111-1111-1111-111111111111",
      fetchImpl: mockFetch,
    });

    const snap = await adapter.fetchSnapshot();
    expect(snap.calls[0].language).toBe("kn");
    expect(snap.calls[0].durationSeconds).toBe(125);
    expect(snap.calls[0].toolCalls).toHaveLength(1);
    expect(snap.calls[0].toolCalls[0].latencyMs).toBeNull();
    expect(snap.calls[1].language).toBe("kanglish");
    expect(snap.calls[1].durationSeconds).toBe(30);
    expect(snap.calls[0].callStatus).toBe("completed");
    expect(snap.calls[2].callStatus).toBe("transferred");

    const details = await adapter.fetchCallDetails("call-kn-1", "journey-kn-1");
    expect(details.language).toBe("kanglish");
    expect(details.journeyHistory).toHaveLength(1);
    expect(details.journeyHistory?.[0].note).toBe("Confirmed slot");
    expect(details.toolCalls).toHaveLength(1);
  });

  it("maps disabled, configured-unverified, and capability fields in fetchIntegrationsSnapshot", async () => {
    const mockFetch: typeof fetch = async (input) => {
      const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url);
      if (url.pathname.endsWith("/telephony/readiness")) {
        return Response.json({
          telephony_provider: "exotel",
          telephony_enabled: false,
          livekit_sip_inbound_enabled: false,
          local_voice_worker_ready: false,
          livekit_connectivity_ready: false,
          sip_trunk_ready: false,
          inbound_dispatch_ready: false,
          human_transfer_ready: false,
          pstn_operational: false,
          fallback_did_configured: true,
          capabilities: {
            inbound_did: false,
            sip_connectivity: false,
            livekit_compatible: false,
            caller_id_preservation: false,
            sip_refer_transfer: false,
            api_based_transfer: false,
            webhooks: false,
            call_recording_controls: false,
            call_lifecycle_events: false,
          },
          detail: "Cloud SIP provider 'exotel' is disabled (TELEPHONY_ENABLED=false).",
        });
      }
      if (url.pathname.endsWith("/his/readiness")) {
        return Response.json({
          provider_mode: "mock_his",
          configured: true,
          operational: true,
          fhir_base_url_configured: false,
          detail: "Mock HIS",
        });
      }
      if (url.pathname.endsWith("/notifications/readiness")) {
        return Response.json({
          notification_provider_mode: "mock",
          event_triggers_enabled: true,
          channels: {},
          limitations: [],
        });
      }
      if (url.pathname.endsWith("/notifications")) {
        return Response.json({ items: [] });
      }
      throw new Error(`Unexpected URL: ${url.pathname}`);
    };

    const adapter = new LiveSupervisorAdapter({
      baseUrl: "http://localhost:8000/api/v1",
      token: "sup-jwt",
      hospitalId: "11111111-1111-1111-1111-111111111111",
      fetchImpl: mockFetch,
    });

    const snap = await adapter.fetchIntegrationsSnapshot();
    expect(snap.telephony.telephonyProvider).toBe("exotel");
    expect(snap.telephony.telephonyEnabled).toBe(false);
    expect(snap.telephony.livekitSipInboundEnabled).toBe(false);
    expect(snap.telephony.localVoiceWorkerReady).toBe(false);
    expect(snap.telephony.pstnOperational).toBe(false);
    expect(snap.telephony.capabilities?.caller_id_preservation).toBe(false);
  });
});

