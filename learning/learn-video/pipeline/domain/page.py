"""Domain models for the interactive HTML5 theater page."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pipeline.domain.alignment import WordTimings
from pipeline.domain.primitives import DomainValidationError, NarrationPhrase, TimestampSeconds


@dataclass(frozen=True)
class ChapterMarker:
    """Single chapter anchored to a narration phrase."""

    phrase: NarrationPhrase
    label: str

    def resolve_payload(self, timings: WordTimings, force_zero: bool) -> dict[str, object]:
        seconds = 0.0 if force_zero else timings.locate_phrase(self.phrase).rounded(1)
        return {"timeSeconds": seconds, "label": self.label}


@dataclass(frozen=True)
class ConceptMarker:
    """Key technical term highlighted on the video timeline."""

    phrase: NarrationPhrase
    definition_pair: tuple[str, str]

    def resolve_payload(self, timings: WordTimings) -> dict[str, object]:
        seconds = timings.locate_phrase(self.phrase).rounded(1)
        return {
            "timeSeconds": seconds,
            "term": self.definition_pair[0],
            "definition": self.definition_pair[1],
        }


@dataclass(frozen=True)
class QuizChoiceSet:
    """Multiple-choice options paired with the zero-based correct index."""

    options: tuple[str, ...]
    correct_index: int

    def __post_init__(self) -> None:
        if not (0 <= self.correct_index < len(self.options)):
            raise DomainValidationError("Quiz correct index is out of range.")


@dataclass(frozen=True)
class QuizItem:
    """Quick self-check question rendered in the theater sidebar."""

    prompt_and_explanation: tuple[str, str]
    choices: QuizChoiceSet

    def to_payload(self) -> dict[str, object]:
        return {
            "question": self.prompt_and_explanation[0],
            "explanation": self.prompt_and_explanation[1],
            "options": list(self.choices.options),
            "correctIndex": self.choices.correct_index,
        }


@dataclass(frozen=True)
class ChapterList:
    """First-Class Collection of video chapters."""

    entries: tuple[ChapterMarker, ...]

    def resolve_payloads(self, timings: WordTimings) -> list[dict[str, object]]:
        return [
            marker.resolve_payload(timings, force_zero=(index == 0))
            for index, marker in enumerate(self.entries)
        ]


@dataclass(frozen=True)
class ConceptList:
    """First-Class Collection of concept glossary markers."""

    entries: tuple[ConceptMarker, ...]

    def resolve_payloads(self, timings: WordTimings) -> list[dict[str, object]]:
        resolved = [marker.resolve_payload(timings) for marker in self.entries]
        return sorted(resolved, key=lambda item: float(item["timeSeconds"]))


@dataclass(frozen=True)
class QuizList:
    """First-Class Collection of quick check items."""

    entries: tuple[QuizItem, ...]

    def to_payloads(self) -> list[dict[str, object]]:
        return [item.to_payload() for item in self.entries]


@dataclass(frozen=True)
class TimelineMarkers:
    """Groups chapter and concept markers cleanly (<= 2 fields)."""

    chapters: ChapterList
    concepts: ConceptList


@dataclass(frozen=True)
class PageEditorialContent:
    """Summary paired with self-check quiz list (<= 2 fields)."""

    summary: str
    quiz: QuizList


@dataclass(frozen=True)
class TheaterPageSpec:
    """Validated theater page specification loaded from page.json."""

    editorial: PageEditorialContent
    markers: TimelineMarkers

    @classmethod
    def load(cls, spec_path: Path) -> TheaterPageSpec:
        raw_data = json.loads(spec_path.read_text(encoding="utf-8"))
        summary = str(raw_data.get("summary") or raw_data.get("resumo") or "").strip()
        chapters = cls._parse_chapters(list(raw_data.get("chapters", [])))
        concepts = cls._parse_concepts(list(raw_data.get("concepts", [])))
        quiz = cls._parse_quiz(list(raw_data.get("quiz", [])))
        return cls(PageEditorialContent(summary, quiz), TimelineMarkers(chapters, concepts))

    def resolve_json_data(
        self,
        title_pair: tuple[str, str],
        duration: TimestampSeconds,
        timings: WordTimings,
    ) -> dict[str, object]:
        return {
            "title": title_pair[0],
            "subtitle": title_pair[1],
            "durationSeconds": duration.rounded(1),
            "summary": self.editorial.summary,
            "chapters": self.markers.chapters.resolve_payloads(timings),
            "concepts": self.markers.concepts.resolve_payloads(timings),
            "quiz": self.editorial.quiz.to_payloads(),
        }

    @staticmethod
    def _parse_chapters(items: list[dict[str, object]]) -> ChapterList:
        markers = tuple(
            ChapterMarker(NarrationPhrase(str(item["at"])), str(item["label"]))
            for item in items
        )
        return ChapterList(markers)

    @staticmethod
    def _parse_concepts(items: list[dict[str, object]]) -> ConceptList:
        markers = tuple(
            ConceptMarker(
                NarrationPhrase(str(item["at"])),
                (str(item["term"]), str(item.get("definition") or item.get("def") or "")),
            )
            for item in items
        )
        return ConceptList(markers)

    @staticmethod
    def _parse_quiz(items: list[dict[str, object]]) -> QuizList:
        parsed = tuple(
            QuizItem(
                (
                    str(item.get("question") or item.get("q") or ""),
                    str(item.get("explanation") or item.get("why") or ""),
                ),
                QuizChoiceSet(
                    tuple(str(option) for option in (item.get("options") or item.get("opts") or [])),
                    int(item.get("correctIndex") if "correctIndex" in item else item.get("ok", 0)),
                ),
            )
            for item in items
        )
        return QuizList(parsed)
