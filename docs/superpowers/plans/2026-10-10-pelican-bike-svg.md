# Pelican Bike SVG Animation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a dependency-free, single-file HTML page that renders a looping SVG animation of a pelican riding a bicycle through a bright harbor scene.

**Architecture:** `pelican-bike.html` owns the page shell, inline SVG artwork, CSS animation definitions, and a small JavaScript controller. SVG groups isolate sky, harbor background, water motion, bicycle, and pelican body parts; JavaScript toggles a root paused state and a CSS duration multiplier for speed buttons.

**Tech Stack:** HTML, inline SVG, CSS keyframes/custom properties, vanilla JavaScript.

---

### Task 1: Create the single-file scene shell

**Files:**
- Create: `pelican-bike.html`

- [ ] **Step 1: Add the page shell and design tokens**

  Create semantic HTML with a responsive wrapper, title/status region, a stage containing one SVG with a `viewBox="0 0 1200 700"`, and a control bar. Define CSS variables for the harbor palette, `--speed-factor: 1`, and a `.stage.is-paused` selector that pauses descendants.

- [ ] **Step 2: Add static SVG background layers**

  Add sky and sea gradients, sun, cloud groups, distant hills, water bands, dock, lighthouse, sailboat, and foreground path. Give moving groups stable IDs: `clouds`, `waves`, and `sailboat`.

- [ ] **Step 3: Add the bicycle and pelican SVG groups**

  Add `#bike` with two wheels, frame, handlebar, seat, and pedal crank. Add `#pelican` with body, neck, head, eye, bill, wing, legs, and feet. Keep body parts in separate groups so keyframes can target them without changing layout.

- [ ] **Step 4: Add CSS motion keyframes**

  Implement `cloud-drift`, `wave-shift`, `boat-bob`, `wheel-spin`, `pedal-cycle`, `body-bob`, `wing-flap`, and `leg-pump`. Apply each animation to the relevant ID/class using `calc(duration * var(--speed-factor))` so all motion responds to speed controls.

- [ ] **Step 5: Add controller behavior**

  Add a `playing` boolean, a pause button that toggles `.is-paused`, updates `aria-pressed`, button text, and status text, plus three speed buttons (`slow`, `standard`, `fast`) that set `--speed-factor` to `1.35`, `1`, or `0.72`, update the selected styling, and expose the current speed text.

### Task 2: Verify behavior and responsive layout

**Files:**
- Modify: `pelican-bike.html`

- [ ] **Step 1: Run a browser smoke check**

  Open `pelican-bike.html` in a local browser tab and confirm the SVG, title, controls, and main background elements are visible.

- [ ] **Step 2: Verify pause and speed controls**

  Click pause/continue and inspect that `aria-pressed`, status text, and `animation-play-state` change. Click each speed button and inspect the root CSS variable plus selected button state.

- [ ] **Step 3: Verify narrow viewport behavior**

  Resize or emulate a narrow viewport and confirm the stage maintains its aspect ratio, the control buttons wrap cleanly, and no text overflows.

- [ ] **Step 4: Run static checks**

  Run `node --check` against an extracted inline script or use browser console inspection to confirm there are no JavaScript errors. Use `git diff --check` to catch whitespace issues.

### Task 3: Finalize artifact

**Files:**
- Modify: `pelican-bike.html`

- [ ] **Step 1: Add reduced-motion handling and accessible labels**

  Add a `prefers-reduced-motion: reduce` media query that shortens or disables decorative motion while preserving the scene and controls. Ensure the SVG has a title/desc, controls have visible labels, and the current state is announced via `aria-live`.

- [ ] **Step 2: Re-run browser verification**

  Repeat the desktop and narrow viewport checks after the accessibility/reduced-motion additions.

- [ ] **Step 3: Review only task files**

  Run `git status --short`, `git diff --check`, and inspect the final file to confirm only the new HTML and planned docs are part of this work.
