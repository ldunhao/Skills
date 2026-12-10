"""Unit tests for WordSequenceMatcher, ConceptPauseStretcher, and WordTimings lookup."""

from __future__ import annotations

import numpy as np

from pipeline.adapters.aligners.whisper_aligner import (
    SAMPLE_RATE_HZ,
    ConceptPauseStretcher,
    HeardWord,
    WordSequenceMatcher,
)
from pipeline.domain.alignment import WordReference, WordTiming, WordTimings
from pipeline.domain.primitives import LineIdentifier, NarrationPhrase, TimestampSeconds
from pipeline.domain.script import ScriptLines


def test_word_sequence_matcher_interpolates_unheard_tokens() -> None:
    indexed = (("Saga", 0), ("Pattern", 0), ("avoids", 0), ("locks", 0))
    heard = (
        HeardWord("saga", (0.2, 0.5)),
        HeardWord("avoids", (1.0, 1.3)),
        HeardWord("locks", (1.4, 1.8)),
    )

    timeline, metrics = WordSequenceMatcher().match(indexed, heard)
    assert metrics.matched_words == 3
    assert metrics.total_words == 4
    assert timeline.start_at(0).rounded(2) == 0.2
    assert 0.5 <= timeline.start_at(1).rounded(2) <= 1.0
    assert timeline.end_at(3).rounded(2) == 1.8


def test_concept_pause_stretcher_inserts_breathing_room() -> None:
    lines = ScriptLines.from_payloads(
        [
            {"id": "a1", "act": "summary", "text": "First idea.", "concept": True},
            {"id": "a2", "act": "closing", "text": "Second idea."},
        ]
    )
    heard = (
        HeardWord("first", (0.1, 0.4)),
        HeardWord("idea", (0.4, 0.8)),
        HeardWord("second", (0.9, 1.2)),
        HeardWord("idea", (1.2, 1.6)),
    )
    timeline, _ = WordSequenceMatcher().match(lines.indexed_words(), heard)
    waveform = np.ones(int(2.0 * SAMPLE_RATE_HZ), dtype=np.float32) * 0.1

    stretched = ConceptPauseStretcher().stretch(waveform, lines, timeline)
    assert stretched.total_added_silence().rounded(2) > 1.0
    assert len(stretched.waveform) > len(waveform)


def test_word_timings_locates_accented_phrase() -> None:
    timings = WordTimings(
        (
            WordTiming(WordReference("Padrão", LineIdentifier("a1")), TimestampSeconds(1.2)),
            WordTiming(WordReference("Saga", LineIdentifier("a1")), TimestampSeconds(1.6)),
            WordTiming(WordReference("evita", LineIdentifier("a1")), TimestampSeconds(2.0)),
        )
    )
    found = timings.locate_phrase(NarrationPhrase("padrao saga"))
    assert found.rounded(2) == 1.2
