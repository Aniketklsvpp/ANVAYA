# Phase 2 - Production and Internal Environment Separation

## Boundary

The `/patient` browser experience remains an internal development and testing simulator. It is not the production patient experience and is not included in production supervisor navigation.

## Implementation

- Added `src/internalSimulator.ts` for one environment boundary.
- Production builds always return `false`, regardless of environment configuration.
- Development builds default to enabled when the flag is omitted.
- Development builds can explicitly disable the simulator with `VITE_ANVAYA_ENABLE_PATIENT_SIMULATOR=false`.
- `/patient` and `/patient/*` render the simulator only when the boundary is enabled.
- The simulator is loaded through a lazy import, keeping it outside the supervisor dashboard's normal render path.
- The supervisor header exposes the `/patient` link only when the simulator is enabled.

## Configuration

Development:

```env
VITE_ANVAYA_ENABLE_PATIENT_SIMULATOR=true
```

Production:

```env
VITE_ANVAYA_ENABLE_PATIENT_SIMULATOR=false
```

Production behavior does not depend on this flag: production mode always blocks the simulator.

## Preserved behavior

- Existing receptionist APIs were not changed.
- Existing `/patient` component and browser microphone/testing functionality remain available.
- Existing patient Playwright scenarios remain in the repository.
- The dashboard remains the supervisor-only production application.

## Verification

Use the existing unit, build, and Playwright suites after Phase 2 changes:

```powershell
npm test
npm run build
npm run test:e2e
```

For an explicit production check, serve the production bundle and request `/patient`:

- The route should fall back to the supervisor dashboard in the production build.
- The production build should contain no simulator navigation link.

## Remaining blocker

Static hosting configuration must perform route fallback to `index.html`; that configuration is deployment-specific and will be finalized in Phases 10-11.
