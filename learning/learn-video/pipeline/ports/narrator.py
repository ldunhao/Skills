"""Narrator port for speech synthesis backends."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pipeline.domain.script import LessonScript


class NarratorPort(Protocol):
    """Synthesizes a LessonScript into a 24 kHz mono WAV recording."""

    def synthesize(self, script: LessonScript, output_wav: Path) -> str:
        """Write raw audio to output_wav and return a concise status line."""
