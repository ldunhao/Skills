"""Application use cases coordinating Colab/Local runtimes with guaranteed teardown."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pipeline.adapters.colab.network_preflight import ColabWebSocketBlockedError
from pipeline.ports.runtime import ExecutionRuntimePort, VoiceRequest


@dataclass(frozen=True)
class RenderWithTeardownUseCase:
    """Renders a lesson and guarantees Colab teardown even when rendering fails."""

    runtime: ExecutionRuntimePort
    keep_session_alive: bool = False

    def execute(self, lesson_directory: Path) -> str:
        already_torn_down = False
        try:
            return self.runtime.run_render(lesson_directory)
        except ColabWebSocketBlockedError:
            already_torn_down = True
            raise
        finally:
            if not already_torn_down:
                self._release_if_needed()

    def _release_if_needed(self) -> None:
        if self.keep_session_alive:
            return
        self.runtime.teardown()


@dataclass(frozen=True)
class VoiceSessionUseCase:
    """Runs narration synthesis and forced alignment on the chosen runtime."""

    runtime: ExecutionRuntimePort
    request: VoiceRequest

    def execute(self, lesson_directory: Path) -> str:
        return self.runtime.run_voice(lesson_directory, self.request)


@dataclass(frozen=True)
class ReviewSessionUseCase:
    """Runs automated preview checks and fetches review frame strips."""

    runtime: ExecutionRuntimePort

    def execute(self, lesson_directory: Path) -> tuple[bool, str]:
        return self.runtime.run_review(lesson_directory)
