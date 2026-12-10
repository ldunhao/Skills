"""Domain model for structured 5-act lesson scripts."""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from pipeline.domain.primitives import (
    DomainValidationError,
    DurationBudget,
    LanguageCode,
    LineIdentifier,
    SpokenText,
    TimestampSeconds,
)

TARGET_WORDS_PER_MINUTE = 154.0
CONCEPT_PAUSE_SECONDS = 1.2
MAXIMUM_SCRIPT_CHARACTERS = 9000


class ScriptAct(str, Enum):
    """Five pedagogical acts enforced for every learning video."""

    SUMMARY = "summary"
    EXAMPLE = "example"
    USE_CASES = "use_cases"
    TRADEOFFS = "tradeoffs"
    CLOSING = "closing"


@dataclass(frozen=True)
class LineMetadata:
    """Pedagogical metadata attached to a spoken line (<= 2 fields)."""

    act: ScriptAct
    closes_concept: bool


@dataclass(frozen=True)
class ScriptLine:
    """Single narration line pairing identity/speech with metadata."""

    identifier: LineIdentifier
    content: LineContent

    @classmethod
    def from_payload(cls, payload: dict[str, object]) -> ScriptLine:
        identifier = LineIdentifier(str(payload["id"]))
        spoken = SpokenText(str(payload["text"]))
        raw_act = str(payload.get("act", ScriptAct.SUMMARY.value))
        metadata = LineMetadata(ScriptAct(raw_act), bool(payload.get("concept", False)))
        return cls(identifier, LineContent(spoken, metadata))

    def key(self) -> str:
        return self.identifier.as_key()

    def narration_text(self) -> str:
        return self.content.narration_text()

    def character_count(self) -> int:
        return self.content.character_count()

    def word_tokens(self) -> tuple[str, ...]:
        return self.content.word_tokens()

    def closes_concept(self) -> bool:
        return self.content.closes_concept()

    def act(self) -> ScriptAct:
        return self.content.act()


@dataclass(frozen=True)
class LineContent:
    """Spoken text paired with pedagogical metadata."""

    spoken_text: SpokenText
    metadata: LineMetadata

    def narration_text(self) -> str:
        return self.spoken_text.as_narration_line()

    def character_count(self) -> int:
        return self.spoken_text.character_count()

    def word_tokens(self) -> tuple[str, ...]:
        return self.spoken_text.word_tokens()

    def closes_concept(self) -> bool:
        return self.metadata.closes_concept

    def act(self) -> ScriptAct:
        return self.metadata.act


@dataclass(frozen=True)
class ScriptLines:
    """First-Class Collection of ordered ScriptLine entries."""

    entries: tuple[ScriptLine, ...]

    def __post_init__(self) -> None:
        if not self.entries:
            raise DomainValidationError("Lesson script must contain at least one spoken line.")
        self._assert_unique_identifiers()

    @classmethod
    def from_payloads(cls, payloads: list[dict[str, object]]) -> ScriptLines:
        return cls(tuple(ScriptLine.from_payload(item) for item in payloads))

    def total_characters(self) -> int:
        return sum(line.character_count() for line in self.entries)

    def total_words(self) -> int:
        return sum(len(line.word_tokens()) for line in self.entries)

    def concept_pause_count(self) -> int:
        return sum(1 for line in self.entries if line.closes_concept())

    def estimated_duration(self) -> TimestampSeconds:
        speech_seconds = (self.total_words() / TARGET_WORDS_PER_MINUTE) * 60.0
        pause_seconds = self.concept_pause_count() * CONCEPT_PAUSE_SECONDS
        return TimestampSeconds(round(speech_seconds + pause_seconds + 1.4, 1))

    def full_narration(self) -> str:
        return "\n".join(line.narration_text() for line in self.entries)

    def indexed_words(self) -> tuple[tuple[str, int], ...]:
        pairs: list[tuple[str, int]] = []
        for line_index, line in enumerate(self.entries):
            self._append_line_words(pairs, line, line_index)
        return tuple(pairs)

    def missing_acts(self) -> frozenset[ScriptAct]:
        present = {line.act() for line in self.entries}
        return frozenset(ScriptAct) - present

    def line_count(self) -> int:
        return len(self.entries)

    def line_at(self, index: int) -> ScriptLine:
        return self.entries[index]

    def _assert_unique_identifiers(self) -> None:
        seen: set[str] = set()
        for line in self.entries:
            key = line.key()
            if key in seen:
                raise DomainValidationError(f"Duplicate script line identifier: '{key}'.")
            seen.add(key)

    @staticmethod
    def _append_line_words(pairs: list[tuple[str, int]], line: ScriptLine, line_index: int) -> None:
        for word in line.word_tokens():
            pairs.append((word, line_index))


@dataclass(frozen=True)
class ScriptHeader:
    """Title, subtitle, and language bundled into two cohesive fields."""

    titles: tuple[str, str]
    language: LanguageCode

    def title(self) -> str:
        return self.titles[0]

    def subtitle(self) -> str:
        return self.titles[1]


@dataclass(frozen=True)
class LessonScript:
    """Root aggregate representing a validated lesson script."""

    header: ScriptHeader
    lines: ScriptLines

    @classmethod
    def load(cls, script_path: Path) -> LessonScript:
        raw_data = json.loads(script_path.read_text(encoding="utf-8"))
        title = str(raw_data["title"]).strip()
        subtitle = str(raw_data.get("sub", "")).strip()
        language = LanguageCode(str(raw_data.get("lang", "pt")))
        lines = ScriptLines.from_payloads(list(raw_data["lines"]))
        return cls(ScriptHeader((title, subtitle), language), lines)

    def validate_for_production(self, budget: DurationBudget) -> None:
        if self.lines.total_characters() > MAXIMUM_SCRIPT_CHARACTERS:
            raise DomainValidationError(
                f"Script length {self.lines.total_characters()} exceeds {MAXIMUM_SCRIPT_CHARACTERS} characters."
            )
        budget.assert_within_budget(self.lines.estimated_duration())

    def title(self) -> str:
        return self.header.title()

    def subtitle(self) -> str:
        return self.header.subtitle()

    def language(self) -> LanguageCode:
        return self.header.language

    def narration_body(self) -> str:
        return self.lines.full_narration()

    def estimated_duration(self) -> TimestampSeconds:
        return self.lines.estimated_duration()
