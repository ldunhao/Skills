"""ExecutionRuntimePort adapter running the full media pipeline on Google Colab Pro."""

from __future__ import annotations

import tarfile
from dataclasses import dataclass, field
from pathlib import Path

from pipeline.adapters.colab.colab_bootstrapper import ColabBootstrapper
from pipeline.adapters.colab.colab_cli_client import ColabCliClient
from pipeline.adapters.colab.network_preflight import (
    ColabWebSocketBlockedError,
    ColabWebSocketPreflight,
    build_terminal_fallback_command,
    is_websocket_permission_error,
)
from pipeline.adapters.local.remotion_runner import RemotionRunner
from pipeline.domain.primitives import LessonSlug
from pipeline.ports.runtime import RuntimeSettings, VoiceRequest


@dataclass(frozen=True)
class ColabRuntimeDependencies:
    """Groups Colab CLI client, bootstrapper, and network preflight cleanly."""

    client: ColabCliClient
    bootstrapper: ColabBootstrapper
    preflight: ColabWebSocketPreflight = field(default_factory=ColabWebSocketPreflight)


@dataclass(frozen=True)
class ColabExecutionRuntime:
    """Runs voice, Colab AI enrichment, fast visual QA review, and 1080p render on Colab GPU."""

    dependencies: ColabRuntimeDependencies
    settings: RuntimeSettings

    def start(self, enable_drive_cache: bool, lesson_directory: Path | None = None) -> str:
        self._verify_websocket(
            stage="start",
            lesson_dir=lesson_directory,
            enable_drive_cache=enable_drive_cache,
        )
        session_msg = self.dependencies.client.ensure_session(
            self.settings.session_name,
            self.settings.accelerator,
        )
        try:
            boot_msg = self.dependencies.bootstrapper.bootstrap(self.settings.session_name, enable_drive_cache)
        except RuntimeError as exc:
            if is_websocket_permission_error(str(exc)):
                self._teardown_and_raise_blocked(
                    stage="start",
                    lesson_dir=lesson_directory,
                    enable_drive_cache=enable_drive_cache,
                )
            raise
        return f"{session_msg}\n{boot_msg}"

    def run_voice(self, lesson_directory: Path, request: VoiceRequest) -> str:
        voice_param = request.voice_override.as_parameter() if request.voice_override else ""
        self._verify_websocket(
            stage="voice",
            lesson_dir=lesson_directory,
            tts=request.narrator_name,
            voice=voice_param,
        )
        remote_dir = self._remote_lesson_dir(lesson_directory)
        self._prepare_remote_dir(remote_dir, stage="voice", lesson_dir=lesson_directory, tts=request.narrator_name, voice=voice_param)
        self._client().upload_file(self._session(), lesson_directory / "script.json", f"{remote_dir}/script.json")

        kokoro_setup = self._lazy_kokoro_snippet(request.narrator_name)
        voice_flag = self._voice_flag(request)
        bash_code = (
            "set -euo pipefail\n"
            "source /content/learn-video/.colab_env\n"
            f"{kokoro_setup}"
            f"python3 -m pipeline.cli voice '{remote_dir}' --runtime local --tts '{request.narrator_name}' {voice_flag}\n"
            "if [ -n \"${LEARN_VIDEO_DRIVE_CACHE_DIR:-}\" ] && [ ! -f \"$LEARN_VIDEO_DRIVE_CACHE_DIR/hf-cache.tar.gz\" ]; then\n"
            "  tar -czf \"$LEARN_VIDEO_DRIVE_CACHE_DIR/hf-cache.tar.gz.tmp\" -C /content/.cache/hf .\n"
            "  mv -f \"$LEARN_VIDEO_DRIVE_CACHE_DIR/hf-cache.tar.gz.tmp\" \"$LEARN_VIDEO_DRIVE_CACHE_DIR/hf-cache.tar.gz\"\n"
            "fi\n"
        )
        outcome = self._client().execute_bash(self._session(), bash_code)
        if not outcome.succeeded():
            output = outcome.combined_output()
            if is_websocket_permission_error(output):
                self._teardown_and_raise_blocked(
                    stage="voice",
                    lesson_dir=lesson_directory,
                    tts=request.narrator_name,
                    voice=voice_param,
                )
            raise RuntimeError(f"Colab voice synthesis failed:\n{output}")

        for artifact in ("audio.mp3", "words.json", "anchors.json"):
            self._download_required(f"{remote_dir}/{artifact}", lesson_directory / artifact)
        return outcome.combined_output()

    def run_enrich(self, lesson_directory: Path) -> str:
        self._verify_websocket(stage="enrich", lesson_dir=lesson_directory)
        remote_dir = self._remote_lesson_dir(lesson_directory)
        bash_code = (
            "set -euo pipefail\n"
            "source /content/learn-video/.colab_env\n"
            f"python3 -m pipeline.cli enrich '{remote_dir}' --runtime local\n"
        )
        outcome = self._client().execute_bash(self._session(), bash_code)
        if not outcome.succeeded():
            output = outcome.combined_output()
            if is_websocket_permission_error(output):
                self._teardown_and_raise_blocked(stage="enrich", lesson_dir=lesson_directory)
            raise RuntimeError(f"Colab AI enrichment failed:\n{output}")
        self._download_required(f"{remote_dir}/page.json", lesson_directory / "page.json")
        return outcome.combined_output()

    def run_review(self, lesson_directory: Path) -> tuple[bool, str]:
        preflight_error = self._run_local_tsc_preflight(lesson_directory)
        if preflight_error:
            return False, preflight_error

        self._verify_websocket(stage="review", lesson_dir=lesson_directory)
        remote_dir = self._remote_lesson_dir(lesson_directory)
        self._client().upload_file(self._session(), lesson_directory / "scenes.tsx", f"{remote_dir}/scenes.tsx")
        bash_code = (
            "set -u\n"
            "source /content/learn-video/.colab_env\n"
            f"python3 -m pipeline.cli review '{remote_dir}' --runtime local\n"
            "rc=$?\n"
            f"if [ -d '{remote_dir}/review' ]; then\n"
            f"  tar -czf '{remote_dir}/review.tar.gz' -C '{remote_dir}/review' --exclude='preview.mp4' .\n"
            "fi\n"
            "exit $rc\n"
        )
        outcome = self._client().execute_bash(self._session(), bash_code)
        output = outcome.combined_output()
        if not outcome.succeeded() and is_websocket_permission_error(output):
            self._teardown_and_raise_blocked(stage="review", lesson_dir=lesson_directory)
        self._sync_review_strips(remote_dir, lesson_directory)
        return outcome.succeeded(), output

    def run_render(self, lesson_directory: Path) -> str:
        preflight_error = self._run_local_tsc_preflight(lesson_directory)
        if preflight_error:
            raise RuntimeError(preflight_error)

        self._verify_websocket(stage="render", lesson_dir=lesson_directory)
        remote_dir = self._remote_lesson_dir(lesson_directory)
        self._client().upload_file(self._session(), lesson_directory / "scenes.tsx", f"{remote_dir}/scenes.tsx")
        bash_code = (
            "set -euo pipefail\n"
            "source /content/learn-video/.colab_env\n"
            f"python3 -m pipeline.cli render '{remote_dir}' --runtime local\n"
        )
        outcome = self._client().execute_bash(self._session(), bash_code)
        if not outcome.succeeded():
            output = outcome.combined_output()
            if is_websocket_permission_error(output):
                self._teardown_and_raise_blocked(stage="render", lesson_dir=lesson_directory)
            raise RuntimeError(f"Colab render failed:\n{output}")

        self._download_required(f"{remote_dir}/video.mp4", lesson_directory / "video.mp4")
        self._download_required(f"{remote_dir}/poster.jpg", lesson_directory / "poster.jpg")
        return outcome.combined_output()

    def teardown(self) -> str:
        return self._client().stop_session(self._session())

    def _verify_websocket(
        self,
        stage: str,
        lesson_dir: Path | None = None,
        tts: str = "edge",
        voice: str = "",
        enable_drive_cache: bool = True,
    ) -> None:
        self.dependencies.preflight.verify_or_raise(
            skill_root=self.dependencies.bootstrapper.skill_root,
            stage=stage,
            gpu=self.settings.accelerator.variant,
            lesson_dir=lesson_dir,
            tts=tts,
            voice=voice,
            enable_drive_cache=enable_drive_cache,
        )

    def _teardown_and_raise_blocked(
        self,
        stage: str,
        lesson_dir: Path | None = None,
        tts: str = "edge",
        voice: str = "",
        enable_drive_cache: bool = True,
    ) -> None:
        self.teardown()
        command = build_terminal_fallback_command(
            skill_root=self.dependencies.bootstrapper.skill_root,
            stage=stage,
            gpu=self.settings.accelerator.variant,
            lesson_dir=lesson_dir,
            tts=tts,
            voice=voice,
            enable_drive_cache=enable_drive_cache,
        )
        raise ColabWebSocketBlockedError(
            reason="colab exec failed with WebSocket Permission denied / closed connection",
            fallback_command=command,
        )

    def _run_local_tsc_preflight(self, lesson_directory: Path) -> str:
        engine_dir = self.dependencies.bootstrapper.skill_root / "engine"
        if not (engine_dir / "node_modules").exists():
            return ""
        remotion = RemotionRunner(self._client().runner, engine_dir)
        workspace = remotion.stage_workspace(lesson_directory)
        outcome = remotion.check_typescript(workspace)
        if outcome.succeeded():
            return ""
        return f"✗ local TypeScript preflight failed (saved a Colab roundtrip):\n{outcome.combined_output()}"

    def _client(self) -> ColabCliClient:
        return self.dependencies.client

    def _session(self):
        return self.settings.session_name

    def _prepare_remote_dir(
        self,
        remote_dir: str,
        stage: str = "voice",
        lesson_dir: Path | None = None,
        tts: str = "edge",
        voice: str = "",
    ) -> None:
        outcome = self._client().execute_bash(self._session(), f"mkdir -p '{remote_dir}'")
        if not outcome.succeeded():
            output = outcome.combined_output()
            if is_websocket_permission_error(output):
                self._teardown_and_raise_blocked(
                    stage=stage,
                    lesson_dir=lesson_dir,
                    tts=tts,
                    voice=voice,
                )
            raise RuntimeError(f"Could not create remote directory {remote_dir}: {output}")

    def _download_required(self, remote_path: str, local_path: Path) -> None:
        downloaded = self._client().download_file(self._session(), remote_path, local_path)
        if not downloaded:
            raise RuntimeError(f"Failed downloading '{remote_path}' from Colab.")

    def _sync_review_strips(self, remote_dir: str, lesson_directory: Path) -> None:
        archive_local = lesson_directory / "review.tar.gz"
        if not self._client().download_file(self._session(), f"{remote_dir}/review.tar.gz", archive_local):
            return
        review_dir = lesson_directory / "review"
        review_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive_local, "r:gz") as archive:
            archive.extractall(review_dir)
        archive_local.unlink(missing_ok=True)

    @staticmethod
    def _remote_lesson_dir(lesson_directory: Path) -> str:
        slug = LessonSlug(lesson_directory.resolve().name)
        return f"/content/lessons/{slug.as_directory_name()}"

    @staticmethod
    def _voice_flag(request: VoiceRequest) -> str:
        if request.voice_override is None:
            return ""
        return f"--voice '{request.voice_override.as_parameter()}'"

    @staticmethod
    def _lazy_kokoro_snippet(narrator_name: str) -> str:
        if narrator_name != "kokoro":
            return ""
        return (
            "if ! command -v espeak-ng >/dev/null 2>&1; then apt-get -qq update && "
            "DEBIAN_FRONTEND=noninteractive apt-get -qq install -y espeak-ng >/dev/null; fi\n"
            "if ! python3 -c 'import kokoro' 2>/dev/null; then pip install -q kokoro; fi\n"
        )
