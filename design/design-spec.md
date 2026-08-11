# AI Automation Studio — Design Spec (Designer → Developer Handoff)

**Mode:** Light only. Dark mode is explicitly forbidden.
**Owner:** Designer (HTML/CSS). JS orchestration belongs to Developer — this doc defines the *contract* (mount points + state shape), not the logic.
**Image policy:** ComfyUI server is offline → no character images. All icons/illustrations are inline SVG or CSS only.

---

## 1. Design Tokens (CSS variables — see `styles.css :root`)

| Token | Value | Use |
|---|---|---|
| `--bg` | `#FFFFFF` | Primary background |
| `--bg-sub` | `#F6F7F9` | Side columns, inputs, code-less surfaces |
| `--text` | `#1A1D21` | Primary text |
| `--text-soft` | `#5B6470` | Secondary text |
| `--text-faint` | `#9AA3AF` | Hints, placeholders |
| `--accent` | `#3B6EF5` | Blue accent (running node, links, primary gradient) |
| `--purple` | `#7C5CFC` | Purple accent (gradient end, research chip) |
| `--green` | `#12A150` | Success / done node / approved |
| `--warn` | `#E0A100` | Warning / needs_revision |
| `--border` | `#E3E6EA` | Default hairline |
| `--border-strong` | `#D2D7DD` | Emphasized hairline |
| `--state-idle` | `#C4CACE` | Idle node dot |
| `--state-failed` | `#E5484D` | Failed node / high severity |
| `--col-pipeline` | `260px` | Left column fixed width |
| `--topbar-h` | `76px` | Top bar height |

Accent gradient (run button, active tab): `linear-gradient(135deg, #3B6EF5 0%, #7C5CFC 100%)`.

---

## 2. Layout (3-column)

```
┌──────────────────────────────────────────────────────────┐
│ TOPBAR  brand | input | preset-chips(3) | run-btn         │ 76px
├──────────┬───────────────────────────┬────────────────────┤
│ PIPELINE │      LOG TIMELINE          │   RESULT PANEL     │
│ 260px    │      (1fr)                 │   380px            │
│ 5 nodes  │      streaming log         │   score badge +    │
│ + summary│      (auto-scroll bottom)  │   tabs(doc/code/   │
│          │                            │   review)          │
└──────────┴───────────────────────────┴────────────────────┘
```

Grid: `grid-template-columns: var(--col-pipeline) 1fr 380px`.
Responsive: `@media (max-width: 1024px)` collapses to vertical stack (columns become full-width, scroll as one page).

---

## 3. Mount Points (stable contract for Developer)

IDs you must target from JS:

| ID | Element | Developer fills |
|---|---|---|
| `#input-bar` | `<header>` | Contains brand, input, chips, run btn |
| `#prompt-input` | `<input>` | Read `.value` on run |
| `#preset-chips` | `.chips` | 3 `<button class="chip">`, each `data-preset`, `data-intent` |
| `#run-btn` | `<button>` | Attach click → `orchestrator.run(prompt)` |
| `#pipeline-col` | `<aside>` | 5 `.node` children |
| `#log-timeline` | `<section>` | Append `.log-entry` into `[data-slot="log-list"]` |
| `#result-panel` | `<aside>` | Tab container + slots |
| `#tab-doc` | tabpanel | `[data-slot="doc-content"]` |
| `#tab-code` | tabpanel | `[data-slot="code-content"]` |
| `#tab-review` | tabpanel | `[data-slot="review-content"]` |
| `#score-badge` | `.score-badge` | Set `data-score`, `data-verdict`; text from `data-slot="score-value"` |

**Data slots (inside fixed containers, Developer injects content):**
- `[data-slot="meta"]` — per-node one-liner (e.g. `notes(findings 4, outline 3)`)
- `[data-slot="log-list"]` — log entries appended here; remove `[data-slot="log-empty"]` on first run
- `[data-slot="doc-content"]` / `[data-slot="code-content"]` / `[data-slot="review-content"]`
- `[data-slot="summary-done"]` / `[data-slot="summary-total"]` / `[data-slot="summary-duration"]`

---

## 4. Component Specs

### 4.1 Top Bar
- Brand: SVG logo (gradient rect + "A" path) + name + sub. No raster asset.
- Input: pill, `border-radius: 999px`, focus ring `0 0 0 4px rgba(59,110,245,.12)`.
- Chips: pill buttons; hover → blue border + lift. `data-intent` ∈ `research|content|code`.
- Run btn: gradient pill, white text, shadow `--shadow-accent`. Add `disabled` while running.

### 4.2 Pipeline Nodes (left)
5 static `<li class="node">` (order attributes 0–4):
`orchestrator → researcher → writer → coder → reviewer`.
- **State attribute:** `data-state="idle|running|done|failed"` (Developer toggles).
- **Status dot:** `.node__status` — grey idle; blue + `node-pulse` animation when running; green done; red failed.
- **Body:** name + role + `.node__meta` (mono, optional).
- Connector line drawn via `.nodes::before` (do not add/remove).
- Summary strip: progress `done/total` + duration (tabular nums).

**Node state → style map**

| state | border | dot | animation |
|---|---|---|---|
| idle | `--border` | `--state-idle` | none |
| running | `--accent` + 3px glow | `--accent` | `node-pulse 1.2s infinite` |
| done | green-tinted | `--state-done` | none |
| failed | red | `--state-failed` | none |

### 4.3 Log Timeline (center)
- Append `.log-entry` blocks to `[data-slot="log-list"]`; **latest at bottom, auto-scroll container to bottom**.
- Entry structure (class on root = `data-state` for left-border accent):
  ```html
  <div class="log-entry" data-state="running">
    <div class="log-entry__head">
      <span class="log-entry__agent">Researcher</span>
      <span class="log-entry__state log-entry__state--running">running</span>
      <span class="log-entry__time">00:00.8</span>
    </div>
    <div class="log-entry__body">notes(findings 4, outline 3)</div>
  </div>
  ```
- State pill classes: `--running`(blue) / `--done`(green) / `--failed`(red).
- Empty state `[data-slot="log-empty"]` shown until first run; remove on first entry.
- Entry entrance: `log-in` fade+rise.

### 4.4 Result Panel (right)
- **Score badge** `#score-badge`: hidden by default (`hidden` attr). On review, remove `hidden`, set
  `data-score="87"`, `data-verdict="approved|needs_revision"`, and text in `[data-slot="score-value"]`.
  `needs_revision` → amber styling (auto via CSS).
- **Tabs:** `.tab` buttons with `data-tab="doc|code|review"`; active has `.is-active` + `aria-selected="true"`.
  Panels `#tab-doc/#tab-code/#tab-review` toggle `hidden`. **Tab switching is the one interaction**
  Designer expects Developer to wire (or keep active tab static — your call).
- Content injection targets: `[data-slot="doc-content"]` (use `.doc-body` markup),
  `[data-slot="code-content"]` (use `<pre class="code-block">` + `.code-meta`),
  `[data-slot="review-content"]` (use `.review__score` + `ul.review__list` with `.review__item`/`.review__sev`).

**Review severity → chip class**
`low` → `--low` (blue), `med` → `--med` (amber), `high` → `--high` (red).

---

## 5. Animation Reference
- `node-pulse` — running node dot halo (1.2s, ease-in-out, infinite).
- `log-in` — log entry enter (fade + 6px rise, 240ms).
- Tab/run-btn micro-interactions: `transform: translateY(-1px)` on hover/active.

All motion respects `prefers-reduced-motion`? → *Not yet added; Developer may wrap if needed.*

---

## 6. Out of Scope (Designer does NOT touch)
- Any `<script>` / orchestration logic (orchestrator.js, agents.js, adapter.js, memory.js).
- Real LLM calls, network requests, JSON export.
- Character/image generation (ComfyUI offline).

---

## 7. Acceptance for Developer
1. No console errors; zero external network requests.
2. Setting `data-state` on `.node` reflects the correct colour/pulse with no CSS change.
3. Appending `.log-entry` renders styled, auto-scrolls, removes empty state.
4. Injecting into the three `data-slot` containers renders document/code/review correctly.
5. Score badge toggles visible + colours by `data-verdict`.
6. Below 1024px the layout stacks vertically and remains usable.
