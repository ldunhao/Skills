"""Domain models for word-level forced alignment and timeline anchors."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pipeline.domain.primitives import (
    DomainValidationError,
    DurationBudget,
    LineIdentifier,
    NarrationPhrase,
    TimestampSeconds,
)


@dataclass(frozen=True)
class WordReference:
    """Word text paired with its owning script line."""

    spoken_word: str
    line_identifier: LineIdentifier

    def normalized(self) -> str:
        return NarrationPhrase.normalize_word(self.spoken_word)

    def line_key(self) -> str:
        return self.line_identifier.as_key()


@dataclass(frozen=True)
class WordTiming:
    """Single word anchored to an exact playback timestamp."""

    reference: WordReference
    timestamp: TimestampSeconds

    @classmethod
    def from_payload(cls, payload: dict[str, object]) -> WordTiming:
        reference = WordReference(str(payload["w"]), LineIdentifier(str(payload["line"])))
        timestamp = TimestampSeconds(float(payload["t"]))
        return cls(reference, timestamp)

    def matches_token(self, normalized_token: str) -> bool:
        return self.reference.normalized() == normalized_token

    def to_payload(self) -> dict[str, object]:
        return {
            "w": self.reference.spoken_word,
            "t": self.timestamp.rounded(3),
            "line": self.reference.line_key(),
        }


@dataclass(frozen=True)
class WordTimings:
    """First-Class Collection providing phrase-to-timestamp lookup."""

    entries: tuple[WordTiming, ...]

    @classmethod
    def load(cls, words_path: Path) -> WordTimings:
        raw_items = json.loads(words_path.read_text(encoding="utf-8"))
        return cls(tuple(WordTiming.from_payload(item) for item in raw_items))

    def locate_phrase(self, phrase: NarrationPhrase) -> TimestampSeconds:
        tokens = phrase.normalized_tokens()
        limit = len(self.entries) - len(tokens) + 1
        for start_index in range(max(0, limit)):
            if self._matches_at(start_index, tokens):
                return self.entries[start_index].timestamp
        raise DomainValidationError(f'Phrase not found in narration: "{phrase.raw_value}"')

    def write_json(self, destination: Path) -> None:
        payload = [entry.to_payload() for entry in self.entries]
        destination.write_text(json.dumps(payload, ensure_ascii=False, indent=0), encoding="utf-8")

    def timestamp_at(self, index: int) -> TimestampSeconds:
        return self.entries[index].timestamp

    def _matches_at(self, start_index: int, tokens: tuple[str, ...]) -> bool:
        for offset, token in enumerate(tokens):
            if not self.entries[start_index + offset].matches_token(token):
                return False
        return True


@dataclass(frozen=True)
class LineAnchors:
    """First-Class Collection mapping script line IDs to start timestamps plus total end."""

    line_starts: tuple[tuple[str, TimestampSeconds], ...]
    total_duration: TimestampSeconds

    @classmethod
    def load(cls, anchors_path: Path) -> LineAnchors:
        raw_data = json.loads(anchors_path.read_text(encoding="utf-8"))
        end_seconds = TimestampSeconds(float(raw_data["end"]))
        starts = tuple(
            (key, TimestampSeconds(float(value)))
            for key, value in raw_data.items()
            if key != "end"
        )
        return cls(starts, end_seconds)

    def write_json(self, destination: Path) -> None:
        payload = {key: timestamp.rounded(3) for key, timestamp in self.line_starts}
        payload["end"] = self.total_duration.rounded(3)
        destination.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def assert_within(self, budget: DurationBudget) -> None:
        budget.assert_within_budget(self.total_duration)


@dataclass(frozen=True)
class AlignmentMetrics:
    """Alignment coverage statistics."""

    matched_words: int
    total_words: int

    def match_percentage(self) -> float:
        if self.total_words == 0:
            return 0.0
        return (100.0 * self.matched_words) / self.total_words

    def assert_minimum_coverage(self, minimum_ratio: float) -> None:
        if self.matched_words < minimum_ratio * self.total_words:
            raise DomainValidationError(
                f"Alignment failed: only {self.matched_words}/{self.total_words} words matched."
            )


@dataclass(frozen=True)
class AlignmentReport:
    """Outcome returned after forced alignment completes."""

    metrics: AlignmentMetrics
    duration_summary: tuple[TimestampSeconds, TimestampSeconds]

    def total_duration(self) -> TimestampSeconds:
        return self.duration_summary[0]

    def added_pauses(self) -> TimestampSeconds:
        return self.duration_summary[1]

    def format_summary(self, engine_label: str) -> str:
        percentage = self.metrics.match_percentage()
        total = self.total_duration().rounded(1)
        pauses = self.added_pauses().rounded(1)
        return (
            f"ok: {self.metrics.matched_words}/{self.metrics.total_words} "
            f"({percentage:.1f}%) words matched, {total}s, +{pauses}s pauses [{engine_label}]"
        )
