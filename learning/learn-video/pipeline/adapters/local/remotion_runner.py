"""Remotion staging, TypeScript verification, fast preview, and GPU/multi-core render runner."""

from __future__ import annotations

import os
import shutil
import socket
import tempfile
from dataclasses import dataclass
from pathlib import Path

from pipeline.ports.command_runner import CommandOutcome, CommandRequest, CommandRunnerPort

PREVIEW_FRAME_STEP = 3


@dataclass(frozen=True)
class RemotionRunner:
    """Stages an isolated Remotion workspace and renders previews, videos, and posters."""

    runner: CommandRunnerPort
    engine_directory: Path

    def stage_workspace(self, lesson_directory: Path) -> Path:
        slug = lesson_directory.resolve().name
        workspace = Path(tempfile.gettempdir()) / f"learn-video-stage-{slug}"
        if workspace.exists():
            shutil.rmtree(workspace)
        workspace.mkdir(parents=True)

        for entry in ("src", "package.json", "tsconfig.json"):
            self._copy_entry(self.engine_directory / entry, workspace / entry)

        node_modules_src = self.engine_directory / "node_modules"
        if node_modules_src.exists():
            (workspace / "node_modules").symlink_to(node_modules_src)

        self._copy_lesson_assets(lesson_directory, workspace)
        return workspace

    def check_typescript(self, workspace: Path) -> CommandOutcome:
        return self.runner.execute(CommandRequest(("npx", "tsc", "--noEmit", "-p", "."), workspace))

    def render_preview(self, workspace: Path, output_mp4: Path) -> CommandOutcome:
        port = str(self._allocate_free_port())
        arguments = self._build_render_args("Stage", output_mp4, port, preview=True)
        return self.runner.execute(CommandRequest(arguments, workspace))

    def render_final(self, workspace: Path, lesson_directory: Path) -> None:
        port = str(self._allocate_free_port())
        video_path = lesson_directory / "video.mp4"
        render_outcome = self.runner.execute(
            CommandRequest(self._build_render_args("Stage", video_path, port, preview=False), workspace)
        )
        if not render_outcome.succeeded():
            raise RuntimeError(f"Remotion final render failed:\n{render_outcome.combined_output()}")
        self._render_poster(workspace, lesson_directory, port)

    def _render_poster(self, workspace: Path, lesson_directory: Path, port: str) -> None:
        poster_png = lesson_directory / "poster.png"
        poster_jpg = lesson_directory / "poster.jpg"
        still_args = (
            "npx",
            "remotion",
            "still",
            "src/index.ts",
            "Poster",
            str(poster_png),
            "--gl=angle",
            f"--port={port}",
            "--log=error",
        )
        still_outcome = self.runner.execute(CommandRequest(still_args, workspace))
        if not still_outcome.succeeded():
            raise RuntimeError(f"Poster capture failed:\n{still_outcome.combined_output()}")
        jpeg_outcome = self.runner.execute(
            CommandRequest(("ffmpeg", "-y", "-loglevel", "error", "-i", str(poster_png), "-q:v", "4", str(poster_jpg)))
        )
        poster_png.unlink(missing_ok=True)
        if not jpeg_outcome.succeeded():
            raise RuntimeError(f"Poster JPEG conversion failed:\n{jpeg_outcome.stderr()}")

    def _build_render_args(
        self,
        composition_id: str,
        output_path: Path,
        port: str,
        preview: bool,
    ) -> tuple[str, ...]:
        concurrency = self._resolve_concurrency()
        base = [
            "npx",
            "remotion",
            "render",
            "src/index.ts",
            composition_id,
            str(output_path),
            "--gl=angle",
            "--hardware-acceleration=if-possible",
            f"--concurrency={concurrency}",
            f"--port={port}",
        ]
        if preview:
            base.extend(
                [
                    "--scale=0.4",
                    f"--every-nth-frame={PREVIEW_FRAME_STEP}",
                    "--x264-preset=ultrafast",
                    "--crf=28",
                    "--log=verbose",
                    "--muted",
                ]
            )
            return tuple(base)
        base.extend(["--codec=h264", "--pixel-format=yuv420p", "--x264-preset=fast", "--crf=20", "--log=error"])
        return tuple(base)

    @staticmethod
    def _resolve_concurrency() -> str:
        override = os.environ.get("REMOTION_CONCURRENCY", "").strip()
        if override:
            return override
        cpus = os.cpu_count() or 2
        return str(max(2, int(cpus * 0.85)))

    @staticmethod
    def _copy_entry(source: Path, destination: Path) -> None:
        if source.is_dir():
            shutil.copytree(source, destination)
            return
        shutil.copy2(source, destination)

    @staticmethod
    def _copy_lesson_assets(lesson_directory: Path, workspace: Path) -> None:
        active_dir = workspace / "src" / "active"
        public_dir = workspace / "public"
        active_dir.mkdir(parents=True, exist_ok=True)
        public_dir.mkdir(parents=True, exist_ok=True)

        shutil.copy2(lesson_directory / "scenes.tsx", active_dir / "activeScene.tsx")
        shutil.copy2(lesson_directory / "anchors.json", active_dir / "anchors.json")
        shutil.copy2(lesson_directory / "words.json", active_dir / "words.json")
        audio_source = lesson_directory / "audio.mp3"
        if audio_source.exists():
            shutil.copy2(audio_source, public_dir / "narration.mp3")

    @staticmethod
    def _allocate_free_port() -> int:
        with socket.socket() as probe:
            probe.bind(("", 0))
            return int(probe.getsockname()[1])
