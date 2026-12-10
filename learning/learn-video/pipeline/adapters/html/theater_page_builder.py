"""Builds an original, zero-dependency HTML5 theater player (video.html) for each lesson."""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from pathlib import Path

from pipeline.domain.alignment import LineAnchors, WordTimings
from pipeline.domain.page import TheaterPageSpec
from pipeline.domain.script import LessonScript


@dataclass(frozen=True)
class TheaterPageBuilder:
    """Combines script.json, words.json, anchors.json, and page.json into video.html."""

    lesson_directory: Path

    def build(self) -> Path:
        script = LessonScript.load(self.lesson_directory / "script.json")
        timings = WordTimings.load(self.lesson_directory / "words.json")
        anchors = LineAnchors.load(self.lesson_directory / "anchors.json")
        spec = TheaterPageSpec.load(self.lesson_directory / "page.json")

        payload = spec.resolve_json_data((script.title(), script.subtitle()), anchors.total_duration, timings)
        output_html = self.lesson_directory / "video.html"
        output_html.write_text(self._render_document(script.title(), payload), encoding="utf-8")
        return output_html

    @staticmethod
    def _render_document(title: str, payload: dict[str, object]) -> str:
        safe_title = html.escape(title)
        serialized = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
        return THEATER_HTML_TEMPLATE.replace("__TITLE__", safe_title).replace("__PAYLOAD__", serialized)


THEATER_HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>__TITLE__</title>
  <style>
    :root {
      --bg: #0b1020;
      --surface: #121a2f;
      --surface-alt: #18233f;
      --border: #263459;
      --text: #e6edf7;
      --muted: #93a4c3;
      --accent: #38bdf8;
      --accent-soft: rgba(56, 189, 248, 0.14);
      --ok: #34d399;
      --bad: #f87171;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, system-ui, -apple-system, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    .layout {
      max-width: 1440px;
      margin: 0 auto;
      padding: 20px;
      display: grid;
      grid-template-columns: minmax(0, 1.65fr) minmax(320px, 0.95fr);
      gap: 20px;
    }
    @media (max-width: 980px) { .layout { grid-template-columns: 1fr; } }
    .stage {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px;
    }
    video {
      width: 100%;
      aspect-ratio: 16 / 9;
      border-radius: 10px;
      background: #000;
      display: block;
    }
    h1 { margin: 14px 0 4px; font-size: 1.4rem; }
    .sub { color: var(--muted); margin: 0 0 12px; font-size: 0.95rem; }
    .summary {
      background: var(--surface-alt);
      border-left: 3px solid var(--accent);
      padding: 10px 14px;
      border-radius: 8px;
      margin: 12px 0 0;
      font-size: 0.95rem;
    }
    .panel {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 18px;
      max-height: calc(100vh - 40px);
      overflow-y: auto;
    }
    .section-title {
      font-size: 0.78rem;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--muted);
      margin: 0 0 8px;
    }
    .chapters, .concepts, .quiz-list { display: flex; flex-direction: column; gap: 6px; }
    .row-btn {
      width: 100%;
      text-align: left;
      background: var(--surface-alt);
      border: 1px solid transparent;
      color: var(--text);
      padding: 9px 11px;
      border-radius: 8px;
      cursor: pointer;
      display: flex;
      gap: 10px;
      align-items: baseline;
      font-size: 0.9rem;
    }
    .row-btn:hover { border-color: var(--accent); }
    .row-btn.active { background: var(--accent-soft); border-color: var(--accent); }
    .time { font-family: "JetBrains Mono", monospace; font-size: 0.8rem; color: var(--accent); min-width: 44px; }
    .concept-def { display: block; font-size: 0.82rem; color: var(--muted); margin-top: 2px; }
    .quiz-card {
      background: var(--surface-alt);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px;
      font-size: 0.88rem;
    }
    .quiz-q { font-weight: 600; margin-bottom: 8px; }
    .quiz-opt {
      display: block;
      width: 100%;
      text-align: left;
      margin: 5px 0;
      padding: 7px 10px;
      border-radius: 7px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      cursor: pointer;
      font-size: 0.84rem;
    }
    .quiz-opt.correct { border-color: var(--ok); background: rgba(52, 211, 153, 0.14); }
    .quiz-opt.wrong { border-color: var(--bad); background: rgba(248, 113, 113, 0.14); }
    .quiz-why { margin-top: 8px; font-size: 0.82rem; color: var(--muted); display: none; }
    .quiz-why.visible { display: block; }
  </style>
</head>
<body>
  <main class="layout">
    <section class="stage">
      <video id="player" controls poster="poster.jpg" src="video.mp4"></video>
      <h1 id="title"></h1>
      <p class="sub" id="subtitle"></p>
      <p class="summary" id="summary"></p>
    </section>
    <aside class="panel">
      <div>
        <h2 class="section-title">Chapters</h2>
        <div class="chapters" id="chapters"></div>
      </div>
      <div>
        <h2 class="section-title">Concepts</h2>
        <div class="concepts" id="concepts"></div>
      </div>
      <div>
        <h2 class="section-title">Quick Self-Check</h2>
        <div class="quiz-list" id="quiz"></div>
      </div>
    </aside>
  </main>
  <script>
    const LESSON = __PAYLOAD__;
    const player = document.getElementById("player");
    const fmt = (sec) => {
      const m = Math.floor(sec / 60);
      const s = Math.floor(sec % 60).toString().padStart(2, "0");
      return `${m}:${s}`;
    };

    document.getElementById("title").textContent = LESSON.title;
    document.getElementById("subtitle").textContent = LESSON.subtitle;
    document.getElementById("summary").textContent = LESSON.summary;

    const chapterButtons = LESSON.chapters.map((chapter) => {
      const btn = document.createElement("button");
      btn.className = "row-btn";
      btn.innerHTML = `<span class="time">${fmt(chapter.timeSeconds)}</span><span></span>`;
      btn.lastChild.textContent = chapter.label;
      btn.onclick = () => { player.currentTime = chapter.timeSeconds; player.play(); };
      document.getElementById("chapters").appendChild(btn);
      return { time: chapter.timeSeconds, element: btn };
    });

    const conceptButtons = LESSON.concepts.map((concept) => {
      const btn = document.createElement("button");
      btn.className = "row-btn";
      const body = document.createElement("span");
      const term = document.createElement("strong");
      term.textContent = concept.term;
      const def = document.createElement("span");
      def.className = "concept-def";
      def.textContent = concept.definition;
      body.appendChild(term);
      body.appendChild(def);
      btn.innerHTML = `<span class="time">${fmt(concept.timeSeconds)}</span>`;
      btn.appendChild(body);
      btn.onclick = () => { player.currentTime = concept.timeSeconds; player.play(); };
      document.getElementById("concepts").appendChild(btn);
      return { time: concept.timeSeconds, element: btn };
    });

    LESSON.quiz.forEach((item) => {
      const card = document.createElement("div");
      card.className = "quiz-card";
      const q = document.createElement("div");
      q.className = "quiz-q";
      q.textContent = item.question;
      card.appendChild(q);
      const why = document.createElement("div");
      why.className = "quiz-why";
      why.textContent = item.explanation;
      item.options.forEach((optText, idx) => {
        const opt = document.createElement("button");
        opt.className = "quiz-opt";
        opt.textContent = optText;
        opt.onclick = () => {
          opt.classList.add(idx === item.correctIndex ? "correct" : "wrong");
          why.classList.add("visible");
        };
        card.appendChild(opt);
      });
      card.appendChild(why);
      document.getElementById("quiz").appendChild(card);
    });

    player.addEventListener("timeupdate", () => {
      const now = player.currentTime;
      const markActive = (list) => {
        let activeIdx = -1;
        list.forEach((entry, idx) => { if (now >= entry.time) activeIdx = idx; });
        list.forEach((entry, idx) => entry.element.classList.toggle("active", idx === activeIdx));
      };
      markActive(chapterButtons);
      markActive(conceptButtons);
    });
  </script>
</body>
</html>
"""
