import { describe, expect, it } from "vitest";
import { isInternalSimulatorEnabled } from "../../internalSimulator";

describe("internal patient simulator boundary", () => {
  it("blocks the simulator in production regardless of configuration", () => {
    expect(
      isInternalSimulatorEnabled({
        isProduction: true,
        configuredValue: "true",
      }),
    ).toBe(false);
  });

  it("allows explicit opt-in in development", () => {
    expect(
      isInternalSimulatorEnabled({
        isProduction: false,
        configuredValue: "true",
      }),
    ).toBe(true);
  });

  it("allows the default development path when no flag is supplied", () => {
    expect(
      isInternalSimulatorEnabled({
        isProduction: false,
        configuredValue: "",
      }),
    ).toBe(true);
  });

  it("blocks explicit opt-out in development", () => {
    expect(
      isInternalSimulatorEnabled({
        isProduction: false,
        configuredValue: "false",
      }),
    ).toBe(false);
  });
});
