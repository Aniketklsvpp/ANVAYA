import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ command }) => ({
  plugins: [
    react(),
    {
      name: "anvaya-internal-simulator-boundary",
      resolveId(source) {
        if (source === "virtual:anvaya-internal-simulator") {
          return "\0virtual:anvaya-internal-simulator";
        }
        return null;
      },
      load(id) {
        if (id === "\0virtual:anvaya-internal-simulator") {
          if (command === "build") {
            return `
export async function loadInternalSimulator() {
  throw new Error("The internal patient simulator is unavailable in production.");
}
`;
          }
          return `
export async function loadInternalSimulator() {
  const module = await import("./src/PatientReceptionist.tsx");
  return { default: module.PatientReceptionist };
}
`;
        }
        return null;
      },
    },
  ],
  server: {
    port: 5173,
    strictPort: true,
  },
}));

