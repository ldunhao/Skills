"""Use case: synthesize narration audio and force-align every word within 10 minutes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pipeline.domain.alignment import AlignmentReport
from pipeline.domain.primitives import DurationBudget
from pipeline.domain.script import LessonScript
from pipeline.ports.aligner import AlignerPort
from pipeline.ports.narrator import NarratorPort


@dataclass(frozen=True)
class SynthesizeAndAlignUseCase:
    """Runs speech synthesis followed by word-level forced alignment."""

    narrator: NarratorPort
    aligner: AlignerPort

    def execute(self, lesson_directory: Path) -> AlignmentReport:
        script = LessonScript.load(lesson_directory / "script.json")
        budget = DurationBudget.ten_minutes()
        script.validate_for_production(budget)

        raw_audio = lesson_directory / "voice.wav"
        self.narrator.synthesize(script, raw_audio)
        report = self.aligner.align(script, raw_audio, lesson_directory)
        budget.assert_within_budget(report.total_duration())
        raw_audio.unlink(missing_ok=True)
        return report
