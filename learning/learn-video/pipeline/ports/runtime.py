"""Execution runtime port abstracting Colab Pro GPU vs local fallback."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pipeline.domain.primitives import GpuAccelerator, SessionName, VoiceName


@dataclass(frozen=True)
class VoiceRequest:
    """Configuration for narration synthesis + alignment."""

    narrator_name: str
    voice_override: VoiceName | None = None


@dataclass(frozen=True)
class RuntimeSettings:
    """Session and cache settings for a runtime environment."""

    session_name: SessionName
    accelerator: GpuAccelerator


class ExecutionRuntimePort(Protocol):
    """Executes heavy media pipeline steps either on Google Colab Pro or locally."""

    def start(self, enable_drive_cache: bool) -> str:
        """Provision/verify runtime dependencies and return readiness summary."""

    def run_voice(self, lesson_directory: Path, request: VoiceRequest) -> str:
        """Produce audio.mp3, words.json, and anchors.json in lesson_directory."""

    def run_enrich(self, lesson_directory: Path) -> str:
        """Generate page.json using Colab AI when available."""

    def run_review(self, lesson_directory: Path) -> tuple[bool, str]:
        """Run automated checks and download/produce review/strip-*.png."""

    def run_render(self, lesson_directory: Path) -> str:
        """Render 1080p video.mp4 and poster.jpg into lesson_directory."""

    def teardown(self) -> str:
        """Release remote resources safely (no-op for local runtime)."""
