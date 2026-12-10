"""Local/worker ExecutionRuntimePort adapter (runs on Colab VM or as local offline fallback)."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from pipeline.adapters.aligners.whisper_aligner import FasterWhisperAligner
from pipeline.adapters.colab.colab_ai_enricher import ColabAiMetadataEnricher
from pipeline.adapters.local.quality_inspector import FrameQualityInspector
from pipeline.adapters.local.remotion_runner import RemotionRunner
from pipeline.adapters.narrators.edge_narrator import EdgeNarrator
from pipeline.adapters.narrators.kokoro_narrator import KokoroNarrator
from pipeline.application.voice_pipeline import SynthesizeAndAlignUseCase
from pipeline.domain.alignment import WordTimings
from pipeline.domain.script import LessonScript
from pipeline.ports.command_runner import CommandRunnerPort
from pipeline.ports.narrator import NarratorPort
from pipeline.ports.runtime import VoiceRequest


@dataclass(frozen=True)
class LocalExecutionRuntime:
    """Runs voice, enrichment, preview QA, and 1080p render in the current OS environment."""

    runner: CommandRunnerPort
    skill_root: Path

    def start(self, enable_drive_cache: bool) -> str:
        missing = [tool for tool in ("ffmpeg", "node", "npx") if not shutil.which(tool)]
        if missing:
            raise RuntimeError(f"Missing local tools: {', '.join(missing)}")
        return "ok: local runtime tools verified"

    def run_voice(self, lesson_directory: Path, request: VoiceRequest) -> str:
        narrator = self._build_narrator(request)
        aligner = FasterWhisperAligner(self.runner)
        report = SynthesizeAndAlignUseCase(narrator, aligner).execute(lesson_directory)
        return report.format_summary(request.narrator_name)

    def run_enrich(self, lesson_directory: Path) -> str:
        script = LessonScript.load(lesson_directory / "script.json")
        timings = WordTimings.load(lesson_directory / "words.json")
        enricher = ColabAiMetadataEnricher()
        return enricher.generate_page_json(script, timings, lesson_directory / "page.json")

    def run_review(self, lesson_directory: Path) -> tuple[bool, str]:
        remotion = RemotionRunner(self.runner, self.skill_root / "engine")
        workspace = remotion.stage_workspace(lesson_directory)

        tsc_outcome = remotion.check_typescript(workspace)
        if not tsc_outcome.succeeded():
            return False, f"✗ TypeScript check failed:\n{tsc_outcome.combined_output()}"

        review_dir = lesson_directory / "review"
        if review_dir.exists():
            shutil.rmtree(review_dir)
        review_dir.mkdir(parents=True)

        preview_mp4 = review_dir / "preview.mp4"
        preview_outcome = remotion.render_preview(workspace, preview_mp4)
        render_log = preview_outcome.combined_output()
        (review_dir / "render.log").write_text(render_log, encoding="utf-8")
        if not preview_mp4.exists() or preview_mp4.stat().st_size == 0:
            return False, f"✗ preview render failed:\n{render_log[-1500:]}"

        report = FrameQualityInspector(self.runner).inspect(preview_mp4, render_log, review_dir)
        return report.passed(), report.format_report()

    def run_render(self, lesson_directory: Path) -> str:
        remotion = RemotionRunner(self.runner, self.skill_root / "engine")
        workspace = remotion.stage_workspace(lesson_directory)
        remotion.render_final(workspace, lesson_directory)
        return f"ok: rendered {lesson_directory / 'video.mp4'} and poster.jpg"

    def teardown(self) -> str:
        return "ok: local runtime requires no remote teardown"

    def _build_narrator(self, request: VoiceRequest) -> NarratorPort:
        if request.narrator_name == "edge":
            return EdgeNarrator(self.runner, request.voice_override)
        return KokoroNarrator(request.voice_override)
