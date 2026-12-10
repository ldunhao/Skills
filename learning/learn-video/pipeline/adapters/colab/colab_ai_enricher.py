"""Zero-API-key metadata enricher using Colab Pro's native google.colab.ai library."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from pipeline.domain.alignment import WordTimings
from pipeline.domain.page import TheaterPageSpec
from pipeline.domain.script import LessonScript

JSON_BLOCK_PATTERN = re.compile(r"\{.*\}", re.DOTALL)


@dataclass(frozen=True)
class ColabAiMetadataEnricher:
    """Uses `from google.colab import ai` to build validated page.json on Colab Pro."""

    preferred_model: str | None = None

    def generate_page_json(
        self,
        script: LessonScript,
        timings: WordTimings,
        destination: Path,
    ) -> str:
        from google.colab import ai

        prompt = self._build_prompt(script)
        raw_reply = self._invoke_colab_ai(ai, prompt)
        payload = self._extract_json_object(raw_reply)
        destination.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        spec = TheaterPageSpec.load(destination)
        spec.resolve_json_data((script.title(), script.subtitle()), timings.timestamp_at(0), timings)
        return f"ok: google.colab.ai generated validated {destination.name}"

    def _invoke_colab_ai(self, ai_module: object, prompt: str) -> str:
        if self.preferred_model:
            return str(ai_module.generate_text(prompt, model_name=self.preferred_model))
        return str(ai_module.generate_text(prompt))

    @staticmethod
    def _build_prompt(script: LessonScript) -> str:
        language = script.language().as_iso_code()
        return (
            f"You are creating interactive chapter metadata for a technical video lesson in language '{language}'.\n"
            f"Title: {script.title()}\n"
            f"Subtitle: {script.subtitle()}\n"
            "Return ONLY valid JSON (no markdown fences) matching this schema:\n"
            '{"summary": "1-2 concise sentences", '
            '"chapters": [{"at": "exact 2-5 word phrase from narration", "label": "Short chapter"}], '
            '"concepts": [{"at": "exact 2-5 word phrase from narration", "term": "Term", "definition": "One crisp line."}], '
            '"quiz": [{"question": "...", "options": ["A", "B", "C"], "correctIndex": 0, "explanation": "..."}]}\n'
            "Rules:\n"
            "- Provide 4-6 chapters covering the 5 acts (summary, example, use cases, tradeoffs, closing).\n"
            "- Provide 4-7 key technical concepts.\n"
            "- Provide 3 practical multiple-choice check questions.\n"
            "- EVERY `at` value MUST be an exact contiguous 2-5 word substring copied verbatim from the narration below.\n\n"
            f"Narration:\n{script.narration_body()}\n"
        )

    @staticmethod
    def _extract_json_object(raw_reply: str) -> dict[str, object]:
        match = JSON_BLOCK_PATTERN.search(raw_reply)
        if not match:
            raise RuntimeError("google.colab.ai did not return a JSON object.")
        return dict(json.loads(match.group(0)))
