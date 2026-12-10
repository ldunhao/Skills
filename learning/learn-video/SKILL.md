---
name: learn-video
description: Create a narrated, animated explanatory video (up to 10 minutes) for any programming topic—covering core summary, concrete example, real use cases, and tradeoffs—rendered on Google Colab Pro GPU (with local fallback), plus interactive post-video Q&A rounds.
argument-hint: "<topic> [--gpu L4|T4|A100|G4] [--runtime colab|local] [--tts edge|kokoro] [--voice <name>] [--out <dir>] [--no-drive-cache]"
---

Produce a narrated, word-synced animated 1080p video (max 10 minutes) explaining any programming or software engineering topic, then cement understanding through interactive Q&A rounds after the user watches it.

## Defaults & Environment

- **Language:** Write `script.json`, narration (`lang`), on-screen labels, `video.html` copy, and all chat messages/quizzes in the **same language as the user's prompt** (e.g., `"lang": "pt"` when prompted in Portuguese).
- **Output directory:** `~/Videos/learning/<slug>/` by default (override via `--out <dir>`), keeping code repositories clean.
- **Colab Pro runtime (default, `--runtime colab`):**
  - Orchestrated through `python3 -m pipeline.cli` (run from this skill's directory) using official `google-colab-cli`.
  - Default accelerator: **`--gpu L4`** (24 GB VRAM Ada Lovelace, ~12 vCPUs, ~53 GB RAM) with automatic fallback (`L4 → T4 high-mem → T4`) if L4 capacity is temporarily unavailable.
  - **Default narrator (`--tts edge`):** Native multilingual neural TTS (`pt-BR-ThalitaMultilingualNeural` for Portuguese, `en-US-AndrewMultilingualNeural` for English) — authentic Brazilian Portuguese prosody that pronounces English technical terms (*evals*, *prompt*, *LLM*, *benchmark*, *pipeline*) cleanly in English. `--tts kokoro` remains available as an offline fallback.
  - **5 TB Google Drive atomic cache ON by default** (`/content/drive/MyDrive/.learn-video-cache`, disable via `--no-drive-cache`): keeps `HF_HOME` on fast local POSIX SSD (`/content/.cache/hf`) and syncs verified `.tar.gz` archives to Drive so symlinks and locks never corrupt. Automatically configures CUDA 12 (`nvidia-cublas-cu12`, `nvidia-cudnn-cu12`) in `LD_LIBRARY_PATH`.
  - **Zero-API-key Colab AI (`google.colab.ai`)** available via `enrich` to auto-generate validated `page.json` metadata directly on Colab without burning local agent tokens.
  - **VS Code Colab companion notebook:** optional `notebook` command exports `<lesson-dir>/colab_runner.ipynb` for interactive inspection in VS Code's official Google Colab extension.
  - **Compute-unit safety:** Never allocate Colab GPU before the user approves `script.json`. `render` always calls `colab stop` in a `finally` guard (unless `--keep` is explicitly passed); on any manual abort, run `python3 -m pipeline.cli stop`.
  - **IPv6 / WebSocket host-terminal fallback:** Before provisioning or executing on Colab, `pipeline.cli` runs a `<1s` IPv6 preflight (`colab.research.google.com:443`). If the agent shell blocks IPv6 with `EACCES` (which breaks `google-colab-cli`'s `websocket-client` without IPv4 fallback), the CLI aborts with exit code `2` **before** burning compute units (or automatically stops any active session) and prints the exact copy-pasteable command for the user's host terminal. When this happens, present that exact command to the user, pause until they run it in their terminal and confirm, and then continue from the downloaded artifacts in `$OUT/`.
- **Local fallback (`--runtime local`):** Runs Kokoro or Edge TTS + CPU `faster-whisper` + local Remotion when offline or out of compute units.

## Steps

### 1. Research & Script (`$OUT/script.json`)

- Create `$OUT` (`~/Videos/learning/<slug>` unless `--out` is passed).
- Verify technical claims against 1–3 primary sources (official docs, specs, or papers) when needed.
- Write `$OUT/script.json` **for the ear**, tagging every line with its pedagogical `act`:
  ```json
  {
    "title": "...",
    "sub": "...",
    "lang": "pt",
    "lines": [
      {"id": "a1", "act": "summary", "text": "One short spoken sentence.", "concept": true}
    ]
  }
  ```
- Cover all **5 explicit pedagogical acts** (`summary`, `example`, `use_cases`, `tradeoffs`, `closing`):
  1. **`summary`**: crisp opening — what the concept is and what problem it solves.
  2. **`example`**: step-by-step concrete walkthrough with real names, values, and state transitions.
  3. **`use_cases`**: concrete scenarios where it shines + 1–2 lines on when **not** to use it.
  4. **`tradeoffs`**: explicit gains AND real downsides (added complexity, latency, consistency/operational cost, debugging overhead).
  5. **`closing`**: sharp one-line final takeaway.
- **Pacing & 10-minute hard cap**:
  - One short sentence per line (~154 words/min with pauses); set `"concept": true` after key ideas for a 1.2s breathing pause.
  - Target **~4–6 min** (~3,500–5,500 chars) for focused topics; up to **8–10 min max** (~8,500–9,000 chars hard ceiling; never exceed 600s).
- Validate locally before asking for approval:
  ```bash
  python3 -m pipeline.cli validate "$OUT"
  ```

### 2. Script Approval Gate *(Mandatory before allocating Colab GPU)*

Pause and present the user with:
- Title, chapters across the 5 acts,
- Key use cases & tradeoffs covered,
- Character count, estimated duration (≤ 10 min), and runtime plan (`Colab --gpu L4`, Drive cache ON/OFF, TTS backend).

Wait for the user's explicit **"ok"** (or edits) before Step 3.

### 3. Provision Colab GPU, Synthesize Voice & Align Words

- **Colab mode (default):**
  ```bash
  python3 -m pipeline.cli start --gpu <GPU> --lesson "$OUT" [--no-drive-cache]
  python3 -m pipeline.cli voice "$OUT" --runtime colab --tts <edge|kokoro> [--voice <name>]
  ```
  - Synthesizes native multilingual narration (default `--tts edge` → `pt-BR-ThalitaMultilingualNeural`) and aligns word timestamps on Colab GPU with CUDA `faster-whisper large-v3-turbo` (`float16`), downloading `audio.mp3`, `words.json`, and `anchors.json` into `$OUT/`.
  - If `start` or `voice` exits with code `2` (`ColabWebSocketBlockedError`), give the user the printed host-terminal fallback command, wait for them to run it in their terminal, and resume at Step 4 once `audio.mp3`, `words.json`, and `anchors.json` are present in `$OUT/`.
  - If duration exceeds 600s, trim `script.json` and re-run `voice`.
- **Optional zero-API-key `page.json` enrichment via `google.colab.ai`:**
  ```bash
  python3 -m pipeline.cli enrich "$OUT" --runtime colab
  ```
  (Skip if you prefer writing `$OUT/page.json` manually or running `--runtime local`.)

### 4. Build Animated Scene (`$OUT/scenes.tsx`)

- Read [`VISUAL_STYLE.md`](VISUAL_STYLE.md) and `engine/src/lesson/templateScene.tsx`.
- Copy `engine/src/lesson/templateScene.tsx` to `$OUT/scenes.tsx` and compose the 5 acts using `StageCanvas`, `CalloutBanner`, `FlowDiagram`, `CodeBlock`, `ConceptCard`, and `TradeoffMatrix` (all components use overshoot-free `useSmoothEntrance` / `SMOOTH_SPRING_CONFIG` from `domain/motion.ts` so animations never bounce or trigger false blinks).
- If you write custom animations inside `scenes.tsx`, always import `useSmoothEntrance` or `SMOOTH_SPRING_CONFIG` (`overshootClamping: true`).
- Sync **every** animation beat to narration speech via `timeline.frameAt("exact phrase")` — never hardcode raw seconds.

### 5. Automated & Visual QA Loop (`review`)

```bash
python3 -m pipeline.cli review "$OUT" --runtime <colab|local>
```
- Runs a **1-second local `tsc --noEmit` preflight** before uploading anything to Colab, then renders a fast preview (`--scale=0.4 --every-nth-frame=3 --x264-preset=ultrafast --crf=28`, parallel concurrency ≥ 2) on Colab, checks `CARD_OVERFLOW` telemetry, calibrated visual blinks, and long frozen stretches (>3s), and downloads `review/strip-*.png` locally.
- Visually inspect **every** `review/strip-*.png` against [`VISUAL_STYLE.md`](VISUAL_STYLE.md). Fix any issue in `$OUT/scenes.tsx` and re-run until `review` exits 0 and all checklist items pass.

### 6. Final 1080p Render & Automatic Colab Stop (`render`)

```bash
python3 -m pipeline.cli render "$OUT" --runtime <colab|local>
```
- Renders full 1080p `video.mp4` + `poster.jpg` on Colab L4, downloads both into `$OUT/`, and **automatically calls `colab stop`** (even on error) to protect compute units.
- If you abort earlier in Steps 3–5, explicitly run `python3 -m pipeline.cli stop`.

### 7. Theater Page (`video.html`), Optional VS Code Notebook & Delivery

- Ensure `$OUT/page.json` exists (generated in Step 3 via `enrich` or written manually), then build the self-contained HTML5 theater player locally:
  ```bash
  python3 -m pipeline.cli page "$OUT"
  ```
- Optionally export the VS Code Colab companion notebook (`$OUT/colab_runner.ipynb`):
  ```bash
  python3 -m pipeline.cli notebook "$OUT"
  ```
- Deliver clickable links to `$OUT/video.mp4` and `$OUT/video.html`, summarize the video's chapters and duration briefly, and invite the user to reply once they finish watching to start the Q&A rounds.

### 8. Post-Video Interactive Quiz Rounds

Once the user confirms they watched the video (or asks to start right away), run the interactive quiz grounded in the video's example, use cases, and tradeoffs:

- **One question at a time.** Wait for the user's answer before asking the next question.
- **3 to 5 questions per round** (hard cap: 5), **maximum of 3 rounds total**:
  - **Round 1 — Core Concepts**: verify the mental model and concrete example from the video.
  - **Round 2 — Use Cases & Tradeoffs**: test choosing when to use/avoid it and recognizing real costs/downsides.
  - **Round 3 — Real-World Scenarios & Pitfalls**: debugging, failure modes, and architectural decisions.
- **Short feedback after every answer**; track missed/partial points and **retest them from a different angle** in the next round.
- **Between-round checkpoint**: show a brief mini-recap (score + gaps) and ask whether to continue or stop. Respect early exit anytime.
- **Wrap-up**: list **Mastered vs To Review**, and offer to save a Markdown summary (`$OUT/notes.md`) only if the user confirms.
