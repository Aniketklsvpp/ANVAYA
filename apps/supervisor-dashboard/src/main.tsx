import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { isInternalSimulatorEnabled } from "./internalSimulator";
import { loadInternalSimulator } from "virtual:anvaya-internal-simulator";
import "./styles.css";

const pathname = window.location.pathname;
const isPatientRoute =
  pathname === "/patient" || pathname.startsWith("/patient/");
const showPatientSimulator =
  isPatientRoute && isInternalSimulatorEnabled();
const PatientReceptionist = lazy(loadInternalSimulator);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {showPatientSimulator ? (
      <Suspense fallback={<div className="demo-banner" role="status">Loading internal simulator...</div>}>
        <PatientReceptionist />
      </Suspense>
    ) : (
      <App />
    )}
  </StrictMode>,
);

