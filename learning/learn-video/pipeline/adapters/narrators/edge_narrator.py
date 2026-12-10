"""Native multilingual Microsoft Edge neural TTS narrator adapter.

Uses pt-BR-ThalitaMultilingualNeural for Brazilian Portuguese so English technical terms
(e.g., evals, prompt, LLM, benchmark, pipeline) are pronounced naturally in English while
keeping authentic native Brazilian Portuguese prosody.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from pathlib import Path

from pipeline.domain.primitives import VoiceName
from pipeline.domain.script import LessonScript
from pipeline.ports.command_runner import CommandRequest, CommandRunnerPort

MAX_SYNTHESIS_ATTEMPTS = 2


@dataclass(frozen=True)
class EdgeNarrator:
    """Synthesizes speech via edge-tts and converts to 24 kHz mono WAV."""

    runner: CommandRunnerPort
    voice_override: VoiceName | None = None

    def synthesize(self, script: LessonScript, output_wav: Path) -> str:
        voice = self._resolve_voice(script.language().default_edge_voice())
        raw_mp3 = output_wav.with_suffix(".edge.mp3")
        self._synthesize_with_retry(script.narration_body(), voice, raw_mp3)
        self._convert_to_wav(raw_mp3, output_wav)
        raw_mp3.unlink(missing_ok=True)
        return f"ok: edge-tts synthesized {output_wav.name} ({voice.as_parameter()})"

    def _resolve_voice(self, fallback: VoiceName) -> VoiceName:
        if self.voice_override is not None:
            return self.voice_override
        return fallback

    def _synthesize_with_retry(self, narration: str, voice: VoiceName, destination: Path) -> None:
        last_error: Exception | None = None
        for attempt in range(MAX_SYNTHESIS_ATTEMPTS):
            try:
                asyncio.run(self._save_edge_audio(narration, voice, destination))
                return
            except Exception as error:
                last_error = error
                if attempt + 1 < MAX_SYNTHESIS_ATTEMPTS:
                    time.sleep(2.0)
        raise RuntimeError(
            f"edge-tts failed after {MAX_SYNTHESIS_ATTEMPTS} attempts ({last_error}). "
            "You can retry with --tts kokoro for offline synthesis."
        )

    @staticmethod
    async def _save_edge_audio(narration: str, voice: VoiceName, destination: Path) -> None:
        import edge_tts

        communicator = edge_tts.Communicate(narration, voice.as_parameter())
        await communicator.save(str(destination))

    def _convert_to_wav(self, source_mp3: Path, destination_wav: Path) -> None:
        request = CommandRequest(
            (
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(source_mp3),
                "-ac",
                "1",
                "-ar",
                "24000",
                str(destination_wav),
            )
        )
        outcome = self.runner.execute(request)
        if not outcome.succeeded():
            raise RuntimeError(f"ffmpeg WAV conversion failed: {outcome.stderr()}")
