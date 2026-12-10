"""Kokoro-82M neural narrator with automatic CUDA GPU acceleration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pipeline.domain.primitives import VoiceName
from pipeline.domain.script import LessonScript

SAMPLE_RATE_HZ = 24000
KOKORO_REPO_ID = "hexgrad/Kokoro-82M"


@dataclass(frozen=True)
class KokoroNarrator:
    """Synthesizes continuous speech via Kokoro-82M on CUDA GPU when available."""

    voice_override: VoiceName | None = None

    def synthesize(self, script: LessonScript, output_wav: Path) -> str:
        import numpy as np
        import soundfile as sf
        import torch
        from kokoro import KPipeline

        device = "cuda" if torch.cuda.is_available() else "cpu"
        language = script.language()
        voice = self._resolve_voice(language.default_kokoro_voice())
        synthesizer = KPipeline(
            lang_code=language.kokoro_pipeline_code(),
            repo_id=KOKORO_REPO_ID,
            device=device,
        )
        waveform = self._collect_waveform(synthesizer, script.narration_body(), voice, np)
        sf.write(output_wav, waveform, SAMPLE_RATE_HZ)
        duration_seconds = len(waveform) / SAMPLE_RATE_HZ
        return f"ok: kokoro synthesized {duration_seconds:.1f}s ({voice.as_parameter()}, device={device})"

    def _resolve_voice(self, fallback: VoiceName) -> VoiceName:
        if self.voice_override is not None:
            return self.voice_override
        return fallback

    @staticmethod
    def _collect_waveform(synthesizer: object, narration: str, voice: VoiceName, np_module: object) -> object:
        chunks = [
            KokoroNarrator._to_numpy(segment.audio, np_module)
            for segment in synthesizer(narration, voice=voice.as_parameter(), split_pattern=r"\n+")
        ]
        return np_module.concatenate(chunks).astype(np_module.float32)

    @staticmethod
    def _to_numpy(audio_tensor: object, np_module: object) -> object:
        if hasattr(audio_tensor, "cpu"):
            return audio_tensor.cpu().numpy()
        return np_module.asarray(audio_tensor)
