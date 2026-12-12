import { useEffect, useRef } from "react";
import { useEntranceReady } from "../Splash";

interface CountUpProps {
  to: number | null;
  duration?: number;
  suffix?: string;
  fallback?: string;
}

export function CountUp({
  to,
  duration = 1.2,
  suffix = "",
  fallback = "N/A",
}: CountUpProps) {
  const entranceReady = useEntranceReady();
  const spanRef = useRef<HTMLSpanElement | null>(null);
  const hasAnimatedRef = useRef(false);

  useEffect(() => {
    const el = spanRef.current;
    if (!el) return;

    if (to === null) {
      el.textContent = fallback;
      return;
    }

    const formatted = `${to.toLocaleString()}${suffix}`;

    if (!entranceReady) {
      return;
    }

    // Only animate once on first load of real data; subsequent updates render directly
    if (hasAnimatedRef.current) {
      el.textContent = formatted;
      return;
    }

    hasAnimatedRef.current = true;
    const durationMs = Math.max(100, duration * 1000);
    let rafId = 0;
    const start = performance.now();

    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / durationMs);
      const eased = 1 - Math.pow(1 - t, 3);
      const current = Math.round(to * eased);
      el.textContent = `${current.toLocaleString()}${suffix}`;
      if (t < 1) {
        rafId = window.requestAnimationFrame(tick);
      }
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [to, duration, suffix, fallback, entranceReady]);

  return (
    <span ref={spanRef} className="tabular-nums">
      {to === null ? fallback : hasAnimatedRef.current ? `${to.toLocaleString()}${suffix}` : `0${suffix}`}
    </span>
  );
}
