"""CUDA-accelerated forced alignment with concept breathing pauses.

Follows Object Calisthenics: zero single-letter identifiers, no `else`, small cohesive
collaborators (WordSequenceMatcher, ConceptPauseStretcher, FasterWhisperAligner).
"""

from __future__ import annotations

import difflib
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from pipeline.domain.alignment import (
    AlignmentMetrics,
    AlignmentReport,
    LineAnchors,
    WordReference,
    WordTiming,
    WordTimings,
)
from pipeline.domain.primitives import LineIdentifier, NarrationPhrase, TimestampSeconds
from pipeline.domain.script import LessonScript, ScriptLines
from pipeline.ports.command_runner import CommandRequest, CommandRunnerPort

SAMPLE_RATE_HZ = 24000
WHISPER_RATE_HZ = 16000
TARGET_CONCEPT_GAP_SECONDS = 1.2
LEAD_SILENCE_SECONDS = 0.4
TAIL_SILENCE_SECONDS = 1.0
CROSSFADE_SECONDS = 0.012
MINIMUM_MATCH_RATIO = 0.6


@dataclass(frozen=True)
class HeardWord:
    """Normalized word token transcribed with start and end timestamps."""

    normalized_text: str
    span_seconds: tuple[float, float]

    def start(self) -> float:
        return self.span_seconds[0]

    def end(self) -> float:
        return self.span_seconds[1]


@dataclass(frozen=True)
class MatchedTimeline:
    """Interpolated start and end arrays aligned to indexed script words."""

    starts: tuple[float, ...]
    ends: tuple[float, ...]

    def start_at(self, index: int) -> TimestampSeconds:
        return TimestampSeconds(self.starts[index])

    def end_at(self, index: int) -> TimestampSeconds:
        return TimestampSeconds(self.ends[index])


class WordSequenceMatcher:
    """Matches transcribed tokens to script words and interpolates gaps."""

    def match(
        self,
        indexed_words: tuple[tuple[str, int], ...],
        heard_words: tuple[HeardWord, ...],
    ) -> tuple[MatchedTimeline, AlignmentMetrics]:
        script_tokens = [NarrationPhrase.normalize_word(word) for word, _ in indexed_words]
        heard_tokens = [heard.normalized_text for heard in heard_words]
        matcher = difflib.SequenceMatcher(None, script_tokens, heard_tokens, autojunk=False)

        starts: list[float | None] = [None] * len(indexed_words)
        ends: list[float | None] = [None] * len(indexed_words)
        self._populate_matching_blocks(matcher, heard_words, starts, ends)

        matched_count = sum(1 for value in starts if value is not None)
        metrics = AlignmentMetrics(matched_count, len(indexed_words))
        metrics.assert_minimum_coverage(MINIMUM_MATCH_RATIO)

        filled_starts = self._interpolate_missing(starts)
        filled_ends = self._interpolate_missing(ends)
        return MatchedTimeline(filled_starts, filled_ends), metrics

    @staticmethod
    def _populate_matching_blocks(
        matcher: difflib.SequenceMatcher[str],
        heard_words: tuple[HeardWord, ...],
        starts: list[float | None],
        ends: list[float | None],
    ) -> None:
        for block in matcher.get_matching_blocks():
            WordSequenceMatcher._copy_block(block, heard_words, starts, ends)

    @staticmethod
    def _copy_block(
        block: difflib.Match,
        heard_words: tuple[HeardWord, ...],
        starts: list[float | None],
        ends: list[float | None],
    ) -> None:
        for offset in range(block.size):
            heard = heard_words[block.b + offset]
            starts[block.a + offset] = heard.start()
            ends[block.a + offset] = heard.end()

    @staticmethod
    def _interpolate_missing(values: list[float | None]) -> tuple[float, ...]:
        known_indices = [index for index, value in enumerate(values) if value is not None]
        known_values = [float(values[index]) for index in known_indices]
        resolved = [
            float(value) if value is not None else float(np.interp(index, known_indices, known_values))
            for index, value in enumerate(values)
        ]
        return tuple(resolved)


@dataclass(frozen=True)
class StretchedAudioResult:
    """Waveform after inserting concept breathing pauses plus per-line shifts."""

    waveform: np.ndarray
    line_shifts: tuple[TimestampSeconds, ...]

    def total_added_silence(self) -> TimestampSeconds:
        if not self.line_shifts:
            return TimestampSeconds(0.0)
        return self.line_shifts[-1]


class ConceptPauseStretcher:
    """Inserts smooth 1.2s breathing pauses after lines that close a concept."""

    def stretch(
        self,
        samples: np.ndarray,
        lines: ScriptLines,
        timeline: MatchedTimeline,
    ) -> StretchedAudioResult:
        boundaries = self._line_word_boundaries(lines.indexed_words())
        working = samples.copy()
        segments: list[np.ndarray] = []
        cursor = 0
        cumulative_shift = 0.0
        shifts: list[TimestampSeconds] = []

        for line_index in range(lines.line_count()):
            shifts.append(TimestampSeconds(cumulative_shift))
            cursor, cumulative_shift = self._maybe_insert_pause(
                working,
                segments,
                lines,
                boundaries,
                timeline,
                line_index,
                cursor,
                cumulative_shift,
            )

        segments.append(working[cursor:])
        lead = np.zeros(int(LEAD_SILENCE_SECONDS * SAMPLE_RATE_HZ), dtype=np.float32)
        tail = np.zeros(int(TAIL_SILENCE_SECONDS * SAMPLE_RATE_HZ), dtype=np.float32)
        combined = np.concatenate([lead, *segments, tail])
        return StretchedAudioResult(combined, tuple(shifts))

    def _maybe_insert_pause(
        self,
        working: np.ndarray,
        segments: list[np.ndarray],
        lines: ScriptLines,
        boundaries: dict[int, tuple[int, int]],
        timeline: MatchedTimeline,
        line_index: int,
        cursor: int,
        cumulative_shift: float,
    ) -> tuple[int, float]:
        if line_index >= lines.line_count() - 1:
            return cursor, cumulative_shift
        if not lines.line_at(line_index).closes_concept():
            return cursor, cumulative_shift

        previous_end = timeline.end_at(boundaries[line_index][1])
        next_start = timeline.start_at(boundaries[line_index + 1][0])
        existing_gap = previous_end.gap_until(next_start)
        extra_silence = max(0.0, TARGET_CONCEPT_GAP_SECONDS - existing_gap.seconds)
        if extra_silence <= 0.02:
            return cursor, cumulative_shift

        midpoint_sample = previous_end.midpoint_to(next_start).sample_index(SAMPLE_RATE_HZ)
        self._append_crossfaded_gap(working, segments, cursor, midpoint_sample, extra_silence)
        return midpoint_sample, cumulative_shift + extra_silence

    @staticmethod
    def _append_crossfaded_gap(
        working: np.ndarray,
        segments: list[np.ndarray],
        cursor: int,
        midpoint_sample: int,
        extra_silence: float,
    ) -> None:
        fade_samples = int(CROSSFADE_SECONDS * SAMPLE_RATE_HZ)
        segment = working[cursor:midpoint_sample].copy()
        if len(segment) > 0:
            fade_len = min(fade_samples, len(segment))
            segment[-fade_len:] *= np.linspace(1.0, 0.0, fade_len)
        silence = np.zeros(int(extra_silence * SAMPLE_RATE_HZ), dtype=np.float32)
        segments.extend([segment, silence])
        remaining = max(0, len(working) - midpoint_sample)
        fade_in_len = min(fade_samples, remaining)
        if fade_in_len > 0:
            working[midpoint_sample : midpoint_sample + fade_in_len] *= np.linspace(0.0, 1.0, fade_in_len)

    @staticmethod
    def _line_word_boundaries(indexed_words: tuple[tuple[str, int], ...]) -> dict[int, tuple[int, int]]:
        first_indices: dict[int, int] = {}
        last_indices: dict[int, int] = {}
        for word_index, (_, line_index) in enumerate(indexed_words):
            if line_index not in first_indices:
                first_indices[line_index] = word_index
            last_indices[line_index] = word_index
        return {idx: (first_indices[idx], last_indices[idx]) for idx in first_indices}


@dataclass(frozen=True)
class WhisperModelSelection:
    """Selected faster-whisper model and execution backend."""

    model_name: str
    device_and_precision: tuple[str, str]

    @classmethod
    def auto_detect(cls) -> WhisperModelSelection:
        if cls._cuda_available():
            model = os.environ.get("WHISPER_MODEL", "large-v3-turbo")
            return cls(model, ("cuda", "float16"))
        model = os.environ.get("WHISPER_MODEL", "small")
        return cls(model, ("cpu", "int8"))

    def label(self) -> str:
        device, precision = self.device_and_precision
        return f"{self.model_name}/{device}/{precision}"

    @staticmethod
    def _cuda_available() -> bool:
        try:
            import ctranslate2

            if ctranslate2.get_cuda_device_count() > 0:
                return True
        except Exception:
            pass
        try:
            import torch

            return bool(torch.cuda.is_available())
        except Exception:
            return False


@dataclass(frozen=True)
class FasterWhisperAligner:
    """Forces alignment via faster-whisper (CUDA large-v3-turbo on Colab, CPU small locally)."""

    runner: CommandRunnerPort
    matcher: WordSequenceMatcher = WordSequenceMatcher()

    def align(
        self,
        script: LessonScript,
        raw_audio: Path,
        lesson_directory: Path,
    ) -> AlignmentReport:
        samples = self._decode_mono_float32(raw_audio, lesson_directory)
        selection = WhisperModelSelection.auto_detect()
        heard_words = self._transcribe(samples, script.language().as_iso_code(), selection)

        indexed_words = script.lines.indexed_words()
        timeline, metrics = self.matcher.match(indexed_words, heard_words)
        stretched = ConceptPauseStretcher().stretch(samples, script.lines, timeline)

        self._write_mp3(stretched.waveform, lesson_directory)
        self._write_timings_and_anchors(script.lines, indexed_words, timeline, stretched, lesson_directory)

        total_duration = TimestampSeconds(round(len(stretched.waveform) / SAMPLE_RATE_HZ, 3))
        report = AlignmentReport(metrics, (total_duration, stretched.total_added_silence()))
        print(report.format_summary(selection.label()))
        return report

    def _decode_mono_float32(self, raw_audio: Path, lesson_directory: Path) -> np.ndarray:
        pcm_path = lesson_directory / "voice_temp.f32"
        request = CommandRequest(
            (
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(raw_audio),
                "-ac",
                "1",
                "-ar",
                str(SAMPLE_RATE_HZ),
                "-f",
                "f32le",
                str(pcm_path),
            )
        )
        outcome = self.runner.execute(request)
        if not outcome.succeeded():
            raise RuntimeError(f"ffmpeg decode failed: {outcome.stderr()}")
        samples = np.fromfile(pcm_path, dtype=np.float32)
        pcm_path.unlink(missing_ok=True)
        return samples

    @staticmethod
    def _transcribe(
        samples: np.ndarray,
        language_code: str,
        selection: WhisperModelSelection,
    ) -> tuple[HeardWord, ...]:
        from faster_whisper import WhisperModel

        resampled = np.interp(
            np.arange(0, len(samples), SAMPLE_RATE_HZ / WHISPER_RATE_HZ),
            np.arange(len(samples)),
            samples,
        ).astype(np.float32)
        device, precision = selection.device_and_precision
        model = WhisperModel(selection.model_name, device=device, compute_type=precision)
        segments, _ = model.transcribe(resampled, language=language_code, word_timestamps=True)
        heard: list[HeardWord] = []
        for segment in segments:
            FasterWhisperAligner._append_segment_words(heard, segment.words or [])
        return tuple(heard)

    @staticmethod
    def _append_segment_words(heard: list[HeardWord], words: object) -> None:
        for word in words:
            normalized = NarrationPhrase.normalize_word(word.word)
            if normalized:
                heard.append(HeardWord(normalized, (float(word.start), float(word.end))))

    def _write_mp3(self, waveform: np.ndarray, lesson_directory: Path) -> None:
        import soundfile as sf

        temp_wav = lesson_directory / "audio_aligned.wav"
        output_mp3 = lesson_directory / "audio.mp3"
        sf.write(temp_wav, waveform, SAMPLE_RATE_HZ)
        request = CommandRequest(
            ("ffmpeg", "-v", "error", "-y", "-i", str(temp_wav), "-b:a", "160k", str(output_mp3))
        )
        outcome = self.runner.execute(request)
        temp_wav.unlink(missing_ok=True)
        if not outcome.succeeded():
            raise RuntimeError(f"ffmpeg MP3 encoding failed: {outcome.stderr()}")

    @staticmethod
    def _write_timings_and_anchors(
        lines: ScriptLines,
        indexed_words: tuple[tuple[str, int], ...],
        timeline: MatchedTimeline,
        stretched: StretchedAudioResult,
        lesson_directory: Path,
    ) -> None:
        lead = TimestampSeconds(LEAD_SILENCE_SECONDS)
        timings = tuple(
            WordTiming(
                WordReference(word_text, LineIdentifier(lines.line_at(line_index).key())),
                timeline.start_at(word_index).shifted_by(stretched.line_shifts[line_index]).shifted_by(lead),
            )
            for word_index, (word_text, line_index) in enumerate(indexed_words)
        )
        word_collection = WordTimings(timings)
        word_collection.write_json(lesson_directory / "words.json")

        first_word_by_line = FasterWhisperAligner._first_word_indices(indexed_words)
        line_starts = tuple(
            (lines.line_at(line_index).key(), word_collection.timestamp_at(first_word_by_line[line_index]))
            for line_index in range(lines.line_count())
        )
        total_duration = TimestampSeconds(round(len(stretched.waveform) / SAMPLE_RATE_HZ, 3))
        LineAnchors(line_starts, total_duration).write_json(lesson_directory / "anchors.json")

    @staticmethod
    def _first_word_indices(indexed_words: tuple[tuple[str, int], ...]) -> dict[int, int]:
        indices: dict[int, int] = {}
        for word_index, (_, line_index) in enumerate(indexed_words):
            if line_index not in indices:
                indices[line_index] = word_index
        return indices
