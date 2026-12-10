# Visual Style & Review Checklist (`learn-video`)

Design rules for crafting high-clarity, 1080p technical teaching animations with `engine/src/components/`.

## Visual Language

- **Stage:** `1920x1080` at `30 fps`, safe padding `88px` on all four edges (`StageCanvas`).
- **Palette:** Dark-slate studio canvas (`#090e1c`), elevated card surfaces (`#111a30` / `#172340`), crisp contrast text (`#f1f5f9` / `#94a3b8`), semantic accents (`#38bdf8` blue for core focus, `#34d399` emerald for benefits, `#fb7185` coral for costs/downsides, `#fbbf24` amber for warnings).
- **Typography:** `Inter` for headings/body and `JetBrains Mono` for code, metrics, and badges (loaded via `@remotion/google-fonts`).
- **One idea per beat:** Never crowd the screen with walls of prose. Prefer short labels (3–7 words), `FlowDiagram` steps, highlighted `CodeBlock` lines, and side-by-side `TradeoffMatrix` bullets.
- **Overshoot-free motion:** Always use `useSmoothEntrance` or `SMOOTH_SPRING_CONFIG` (`overshootClamping: true` in `engine/src/domain/motion.ts`) so entrances settle monotonically with zero bounce or false blink artifacts.
- **Speech-anchored motion:** Every entrance, highlight, and transition MUST come from `timeline.frameAt("exact spoken phrase")` — never hardcoded seconds.

## 5-Act Visual Blueprint

1. **Act 1 — Summary (`CalloutBanner`):** Clear title badge, problem statement, and crisp visual hook.
2. **Act 2 — Concrete Example (`FlowDiagram` + `CodeBlock`):** Animate each node/line step-by-step in sync with the narrator's concrete names and values.
3. **Act 3 — Real Use Cases (`ConceptCard` grid):** 2–3 focused cards showing when to reach for the technology + 1 clear boundary on when to avoid it.
4. **Act 4 — Tradeoffs (`TradeoffMatrix`):** Dedicated side-by-side **Benefits** (emerald) vs **Costs & Downsides** (coral) revealing each point as spoken.
5. **Act 5 — Closing (`CalloutBanner`):** Memorable single-line takeaway.

## Frame-Strip Inspection Checklist

After `python3 -m pipeline.cli review <lesson-dir>` exits 0, visually inspect **every** downloaded `review/strip-*.png` and verify:

- [ ] **Zero overflow:** No text clipped inside any `ConceptCard`, `CodeBlock`, or `TradeoffMatrix`.
- [ ] **Zero blinks:** No element flashes in or out for 1–2 frames during act transitions.
- [ ] **Safe margins:** All content stays comfortably inside the `88px` border padding.
- [ ] **Readable code & diagrams:** Code lines do not wrap awkwardly; flow arrows align cleanly.
- [ ] **Visual rhythm:** No long static stretches (> 2–3s) without a highlight, pulse, or beat change.
- [ ] **Tradeoff clarity:** Benefits and downsides are unmistakably contrasted and legible.
