export const MOTION_CONFIG = {
  easeOut: "cubic-bezier(0.22, 1, 0.36, 1)",
  // Phase 1: Splash (~2.0s total)
  letterStaggerMs: 80,
  letterDurationMs: 450,
  underlineDelayMs: 480,
  underlineDurationMs: 400,
  holdTimeMs: 550,
  splashExitStartMs: 1450,
  splashFadeMs: 450,
  splashUnmountMs: 1950,
  // Phase 2: Dashboard entrance (~1.8s total, starts at splashExitStartMs)
  headerDelayMs: 0,
  navDelayMs: 100,
  kpiStartDelayMs: 250,
  cardStaggerMs: 90,
  cardPillDelayMs: 150,
  liveCallsDelayMs: 600,
  rowStaggerMs: 80,
  detailPanelDelayMs: 720,
  detailTileStaggerMs: 60,
  countDurationSec: 1.2,
  // Optional: set true to play splash once per browser session via sessionStorage
  oncePerSession: false,
} as const;

