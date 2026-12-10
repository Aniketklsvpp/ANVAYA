import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    include: ["src/**/*.test.{ts,tsx}"],
  },
  resolve: {
    alias: {
      "virtual:anvaya-internal-simulator":
        "./src/internalSimulatorLoader.ts",
    },
  },
});
