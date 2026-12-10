"""Forced word-alignment port."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pipeline.domain.alignment import AlignmentReport
from pipeline.domain.script import LessonScript


class AlignerPort(Protocol):
    """Aligns spoken audio to script words and inserts concept breathing pauses."""

    def align(
        self,
        script: LessonScript,
        raw_audio: Path,
        lesson_directory: Path,
    ) -> AlignmentReport:
        """Generate audio.mp3, words.json, anchors.json and return AlignmentReport."""
