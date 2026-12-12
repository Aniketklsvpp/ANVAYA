import { useEffect, useRef } from "react";
import { useEntranceReady } from "../IntroSplash";

interface AnimatedNumberProps {
  value: number | null;
  durationMs?: number;
  suffix?: string;
  fallback?: string;
}

export function AnimatedNumber({
  value,
  durationMs = 650,
  suffix = "",
  fallback = "N/A",
}: AnimatedNumberProps) {
  const entranceReady = useEntranceReady();
  const spanRef = useRef<HTMLSpanElement | null>(null);
  const prevTargetRef = useRef<number | null>(null);
  const currentValueRef = useRef<number>(0);

  useEffect(() => {
    const el = spanRef.current;
    if (!el) return;

    if (!entranceReady) {
      return;
    }

    if (value === null) {
      prevTargetRef.current = null;
      el.textContent = fallback;
      return;
    }

    if (
      typeof window === "undefined" ||
      (typeof window.matchMedia === "function" &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches)
    ) {
      prevTargetRef.current = value;
      currentValueRef.current = value;
      el.textContent = `${value}${suffix}`;
      return;
    }

    // Ignore unrelated parent re-renders or SSE heartbeats when value is unchanged
    if (prevTargetRef.current === value) {
      return;
    }

    const from = prevTargetRef.current === null ? 0 : currentValueRef.current;
    prevTargetRef.current = value;

    let rafId = 0;
    const start = performance.now();

    const tick = (now: number) => {
      const elapsed = Math.min(1, (now - start) / durationMs);
      const eased = 1 - Math.pow(1 - elapsed, 3);
      const next = Math.round(from + (value - from) * eased);
      currentValueRef.current = next;
      el.textContent = `${next}${suffix}`;
      if (elapsed < 1) {
        rafId = window.requestAnimationFrame(tick);
      }
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [value, durationMs, suffix, fallback, entranceReady]);

  return (
    <span ref={spanRef} className="tabular-nums">
      {value === null ? fallback : `${prevTargetRef.current ?? 0}${suffix}`}
    </span>
  );
}
