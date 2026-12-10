# ANVAYA — Phase 8 Design System Specification (`docs/phase-8-design-system.md`)

**Design Principles:** Clinical clarity, calm visual hierarchy, operational scanability, strict truthfulness (live vs simulated vs unavailable), zero decorative clutter, and accessible status semantics (color + icon + text).

---

## 1. Design Tokens

Defined on `:root` in [styles.css](file:///c:/ANVAYA/apps/supervisor-dashboard/src/styles.css):

### Surfaces & Backgrounds
- `--bg-canvas: #f1f5f9` — Application page canvas
- `--bg-surface: #ffffff` — Elevated panel / card surface
- `--bg-subtle: #f8fafc` — Inset secondary containers, table stripes, slot tiles
- `--bg-header: #0b2545` — Deep clinical navy brand header
- `--bg-header-border: #173a67` — Header bottom divider

### Text Hierarchy
- `--text-primary: #0f172a` — Primary headings, values, patient & supervisor copy (`>= 14:1` on white)
- `--text-secondary: #334155` — Field labels, supporting metadata (`>= 8.5:1` on white)
- `--text-muted: #64748b` — Secondary captions, timestamps (`>= 4.6:1` on white)
- `--text-on-dark: #ffffff` / `--text-on-dark-muted: #cbd5e1` — Topbar text

### Brand & Interactive Accents
- `--accent: #0f4c81` — Primary clinical blue (tabs, primary CTA, selected states)
- `--accent-hover: #0c3d68` — Primary CTA hover
- `--accent-soft: #e8f1fa` — Selected row / slot / step tint
- `--accent-border: #93c5fd` — Selected card / focus accent

### Semantic Status Tokens (Paired with Icon + Text Label)
- **Success (`ok`):** `--ok: #15803d`, `--ok-soft: #dcfce7`, `--ok-border: #86efac`
- **Warning (`warn`):** `--warn: #b45309`, `--warn-soft: #fef3c7`, `--warn-border: #fcd34d`
- **Critical (`danger`):** `--danger: #b91c1c`, `--danger-soft: #fee2e2`, `--danger-border: #fca5a5`
- **Informational (`info`):** `--info: #1d4ed8`, `--info-soft: #eff6ff`, `--info-border: #bfdbfe`
- **Neutral (`neutral`):** `--neutral: #334155`, `--neutral-soft: #e2e8f0`, `--neutral-border: #cbd5e1`

### Borders, Radii, Shadows, Focus & Typography
- `--border: #dbe3ee` / `--border-strong: #cbd5e1`
- `--radius-sm: 6px` (controls, inputs, compact chips), `--radius-md: 10px` (panels, alert boxes), `--radius-pill: 999px` (status pills)
- `--shadow-sm: 0 1px 2px rgba(15, 23, 42, 0.05)`, `--shadow-md: 0 8px 24px rgba(15, 23, 42, 0.12)`
- `--focus-ring: 0 0 0 3px rgba(15, 76, 129, 0.25)` (`:focus-visible` across every interactive control)
- `--font-sans` (`14px` base, tabular numerals for KPIs/timers), `--font-mono` (`12px` IDs, booking refs, timestamps)

---

## 2. Shared Component Primitives

Implemented under [src/components/ui/](file:///c:/ANVAYA/apps/supervisor-dashboard/src/components/ui/UiPrimitives.tsx):

1. **`AppHeader`** — Unified topbar across `/` and `/patient` with brand badge, workspace subtitle, cross-navigation link, and status/action slot.
2. **`StatusBadge`** — Accessible status indicator combining semantic tone (`ok | warn | danger | info | neutral`), optional single-weight SVG icon, and explicit uppercase/clear text label.
3. **`AlertBanner`** — Unified feedback container (`info | warn | danger | ok`) with `role="alert"` (critical/warning) or configurable polite announcement, icon, title, and action slot.
4. **`ConfirmDialog`** — Accessible confirmation modal (`role="dialog" aria-modal="true"`) with Escape-key dismissal and focus management.
5. **`SkeletonPanel`** — Pulsing (respecting `prefers-reduced-motion`) placeholder rows replacing blank loading strings.
6. **`EmptyState`** — Consistent centered empty state with icon, title, and actionable explanation.
7. **`ToastList`** — Non-blocking corner notifications for supervisor actions and feedback.
8. **`Icons`** ([Icons.tsx](file:///c:/ANVAYA/apps/supervisor-dashboard/src/components/ui/Icons.tsx)) — Single coherent 1.75px-stroke SVG icon family.

---

## 3. Responsive Breakpoints & Accessibility Standards

- **Breakpoints:** Desktop (`>= 1081px`), Tablet Landscape (`<= 1080px`: split panes stack), Tablet Portrait (`<= 960px`: receptionist two-column workspace stacks, full-width slot controls), Mobile (`<= 640px` / `<= 430px`: wrapped header/tabs, horizontal `.table-scroll` containers, full-width touch-friendly buttons `min-height: 40px`).
- **Accessibility:** Keyboard-navigable call table rows (`tabIndex={0}`, `Enter`/`Space`, `aria-selected`), `<th scope="col">`, visible `:focus-visible` rings, labeled inputs, screen-reader live regions (`aria-live="polite"`), and `@media (prefers-reduced-motion: reduce)` animation suppression.
