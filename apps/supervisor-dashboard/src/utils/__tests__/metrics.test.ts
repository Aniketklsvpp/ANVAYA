import { describe, expect, it } from "vitest";
import type { EscalationAlert } from "../../types/supervisor";
import { computeDashboardMetrics } from "../metrics";

function escalation(id: string, status: EscalationAlert["status"]): EscalationAlert {
  return {
    id,
    callRef: "call-1",
    reason: "Test escalation",
    urgencyClassification: "HIGH",
    callSummary: "Test summary",
    verifiedPatientInfo: null,
    completedActions: [],
    status,
    assignedStaff: null,
    createdAt: "2026-12-01T10:00:00Z",
  };
}

describe("computeDashboardMetrics", () => {
  it("counts OPEN and CLAIMED escalations as pending, excluding terminal states", () => {
    const metrics = computeDashboardMetrics(
      [],
      [
        escalation("open", "OPEN"),
        escalation("claimed", "CLAIMED"),
        escalation("resolved", "RESOLVED"),
        escalation("closed", "CLOSED"),
      ],
      false,
    );

    expect(metrics.pendingEscalations).toBe(2);
  });

  it("uses the backend total when the snapshot supplies it", () => {
    const metrics = computeDashboardMetrics(
      [],
      [escalation("open", "OPEN")],
      false,
      7,
    );

    expect(metrics.pendingEscalations).toBe(7);
  });
});
