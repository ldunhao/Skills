"""Metadata enricher port for generating page.json editorial content."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pipeline.domain.alignment import WordTimings
from pipeline.domain.script import LessonScript


class MetadataEnricherPort(Protocol):
    """Generates validated page.json metadata from a lesson script and timings."""

    def generate_page_json(
        self,
        script: LessonScript,
        timings: WordTimings,
        destination: Path,
    ) -> str:
        """Write a validated page.json file and return a status message."""
