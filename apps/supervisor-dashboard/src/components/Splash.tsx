import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

const WORDMARK_LETTERS = ["A", "N", "V", "A", "Y", "A"] as const;

type SplashPhase = "visible" | "exiting" | "done";

interface MotionContextValue {
  dashboardReady: boolean;
  entranceActive: boolean;
}

const MotionContext = createContext<MotionContextValue>({
  dashboardReady: true,
  entranceActive: false,
});

export function useEntranceReady(): boolean {
  return useContext(MotionContext).dashboardReady;
}

export function useEntranceActive(): boolean {
  return useContext(MotionContext).entranceActive;
}

interface SplashProps {
  children: ReactNode;
}

export function Splash({ children }: SplashProps) {
  const [phase, setPhase] = useState<SplashPhase>("visible");
  const [dashboardReady, setDashboardReady] = useState<boolean>(false);
  const [entranceActive, setEntranceActive] = useState<boolean>(false);

  useEffect(() => {
    const exitTimer = window.setTimeout(() => {
      setPhase("exiting");
      setDashboardReady(true);
      setEntranceActive(true);
    }, 950);

    const doneTimer = window.setTimeout(() => {
      setPhase("done");
    }, 1400);

    const enterDoneTimer = window.setTimeout(() => {
      setEntranceActive(false);
    }, 1900);

    return () => {
      window.clearTimeout(exitTimer);
      window.clearTimeout(doneTimer);
      window.clearTimeout(enterDoneTimer);
    };
  }, []);

  const shellClass = !dashboardReady
    ? "anvaya-app-shell anvaya-app-shell--hidden"
    : entranceActive
      ? "anvaya-app-shell anvaya-app-shell--entering"
      : "anvaya-app-shell";

  return (
    <MotionContext.Provider value={{ dashboardReady, entranceActive }}>
      <div className="anvaya-bg-canvas" aria-hidden="true">
        <div className="anvaya-bg-dots" />
        <div className="anvaya-bg-grid" />
      </div>
      <div className={shellClass}>{children}</div>
      {phase !== "done" && (
        <div
          className={`anvaya-splash ${phase === "exiting" ? "anvaya-splash--exiting" : ""}`}
          data-testid="anvaya-splash"
          aria-hidden="true"
        >
          <div className="anvaya-bg-dots" aria-hidden="true" />
          <div className="anvaya-bg-grid" aria-hidden="true" />
          <div className="anvaya-splash-lockup">
            <div className="anvaya-splash-mask">
              <div className="anvaya-splash-wordmark">
                {WORDMARK_LETTERS.map((letter, index) => (
                  <span
                    key={`${letter}-${index}`}
                    className={`anvaya-splash-letter ${index >= 4 ? "anvaya-splash-letter--coral" : ""}`.trim()}
                    style={{ animationDelay: `${index * 55}ms` }}
                  >
                    {letter}
                  </span>
                ))}
              </div>
            </div>
            <div className="anvaya-splash-underline" />
          </div>
        </div>
      )}
    </MotionContext.Provider>
  );
}
