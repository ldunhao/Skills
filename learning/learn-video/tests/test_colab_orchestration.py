"""Unit tests for ColabCliClient, RenderWithTeardownUseCase, and VS Code notebook generator."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from pipeline.adapters.colab.colab_bootstrapper import ColabBootstrapper
from pipeline.adapters.colab.colab_cli_client import ColabCliClient
from pipeline.adapters.colab.colab_runtime import ColabExecutionRuntime, ColabRuntimeDependencies
from pipeline.adapters.colab.network_preflight import (
    ColabWebSocketBlockedError,
    ColabWebSocketPreflight,
    is_websocket_permission_error,
)
from pipeline.adapters.colab.notebook_generator import ColabNotebookGenerator
from pipeline.application.session_orchestrator import RenderWithTeardownUseCase
from pipeline.domain.primitives import GpuAccelerator, LessonSlug, SessionName
from pipeline.ports.command_runner import CommandOutcome, CommandRequest
from pipeline.ports.runtime import RuntimeSettings, VoiceRequest


@dataclass
class FakeCommandRunner:
    """Deterministic fake CommandRunnerPort recording every invoked CLI command."""

    recorded: list[tuple[str, ...]] = field(default_factory=list)
    fail_on_subcommand: str = ""

    def execute(self, request: CommandRequest, stdin_text: str = "") -> CommandOutcome:
        self.recorded.append(request.arguments)
        if self.fail_on_subcommand and self.fail_on_subcommand in request.arguments:
            return CommandOutcome(1, ("", "simulated error"))
        return CommandOutcome(0, ("ok", ""))


@dataclass
class FailingRenderRuntime:
    """Fake runtime verifying that teardown ALWAYS executes even if render raises."""

    torn_down: bool = False

    def start(self, enable_drive_cache: bool) -> str:
        return "started"

    def run_voice(self, lesson_directory: Path, request: VoiceRequest) -> str:
        return "voiced"

    def run_enrich(self, lesson_directory: Path) -> str:
        return "enriched"

    def run_review(self, lesson_directory: Path) -> tuple[bool, str]:
        return True, "ok"

    def run_render(self, lesson_directory: Path) -> str:
        raise RuntimeError("GPU render crashed")

    def teardown(self) -> str:
        self.torn_down = True
        return "stopped"


def test_colab_cli_provisions_l4_when_session_not_active() -> None:
    runner = FakeCommandRunner(fail_on_subcommand="status")
    client = ColabCliClient(runner, "/usr/local/bin/colab")
    message = client.ensure_session(SessionName("learn-video"), GpuAccelerator("L4"))

    assert "provisioned" in message
    assert ("/usr/local/bin/colab", "new", "-s", "learn-video", "--gpu", "L4") in runner.recorded


def test_colab_cli_falls_back_from_unavailable_l4_to_t4_high_mem() -> None:
    @dataclass
    class L4UnavailableRunner:
        recorded: list[tuple[str, ...]] = field(default_factory=list)

        def execute(self, request: CommandRequest, stdin_text: str = "") -> CommandOutcome:
            self.recorded.append(request.arguments)
            if "status" in request.arguments:
                return CommandOutcome(1, ("", "no session"))
            if "L4" in request.arguments:
                return CommandOutcome(1, ("", "L4 capacity unavailable"))
            return CommandOutcome(0, ("ok", ""))

    runner = L4UnavailableRunner()
    client = ColabCliClient(runner, "/usr/local/bin/colab")
    message = client.ensure_session(SessionName("learn-video"), GpuAccelerator("L4"))

    assert "fallback" in message
    assert "T4 (high-mem)" in message
    assert ("/usr/local/bin/colab", "new", "-s", "learn-video", "--gpu", "L4") in runner.recorded
    assert ("/usr/local/bin/colab", "new", "-s", "learn-video", "--gpu", "T4", "--high-mem") in runner.recorded


def test_render_use_case_always_stops_colab_even_on_failure(tmp_path: Path) -> None:
    runtime = FailingRenderRuntime()
    use_case = RenderWithTeardownUseCase(runtime, keep_session_alive=False)

    with pytest.raises(RuntimeError, match="GPU render crashed"):
        use_case.execute(tmp_path)

    assert runtime.torn_down is True


def test_notebook_generator_writes_valid_vscode_colab_ipynb(tmp_path: Path) -> None:
    notebook_path = ColabNotebookGenerator(LessonSlug("event-sourcing")).write_notebook(tmp_path)
    parsed = json.loads(notebook_path.read_text(encoding="utf-8"))

    assert parsed["nbformat"] == 4
    assert parsed["metadata"]["colab"]["gpuType"] == "L4"
    assert len(parsed["cells"]) == 5


def test_colab_start_aborts_before_provisioning_when_ipv6_eacces_detected(tmp_path: Path) -> None:
    runner = FakeCommandRunner()
    client = ColabCliClient(runner, "/usr/local/bin/colab")
    bootstrapper = ColabBootstrapper(client, tmp_path / "skill")
    preflight = ColabWebSocketPreflight(probe=lambda: True)
    runtime = ColabExecutionRuntime(
        ColabRuntimeDependencies(client, bootstrapper, preflight),
        RuntimeSettings(SessionName("learn-video"), GpuAccelerator("L4")),
    )
    lesson_dir = tmp_path / "rag"

    with pytest.raises(ColabWebSocketBlockedError) as exc_info:
        runtime.start(enable_drive_cache=True, lesson_directory=lesson_dir)

    assert runner.recorded == []
    assert f"voice {lesson_dir}" in exc_info.value.fallback_command
    assert "start --gpu L4" in exc_info.value.fallback_command


def test_colab_voice_stops_session_and_emits_fallback_on_midflight_websocket_error(tmp_path: Path) -> None:
    @dataclass
    class WebSocketFailingRunner:
        recorded: list[tuple[str, ...]] = field(default_factory=list)

        def execute(self, request: CommandRequest, stdin_text: str = "") -> CommandOutcome:
            self.recorded.append(request.arguments)
            if "exec" in request.arguments:
                return CommandOutcome(1, ("", "WebSocketConnectionClosedException: Connection is already closed."))
            return CommandOutcome(0, ("ok", ""))

    runner = WebSocketFailingRunner()
    client = ColabCliClient(runner, "/usr/local/bin/colab")
    bootstrapper = ColabBootstrapper(client, tmp_path / "skill")
    preflight = ColabWebSocketPreflight(probe=lambda: False)
    runtime = ColabExecutionRuntime(
        ColabRuntimeDependencies(client, bootstrapper, preflight),
        RuntimeSettings(SessionName("learn-video"), GpuAccelerator("L4")),
    )
    lesson_dir = tmp_path / "rag"
    lesson_dir.mkdir()
    (lesson_dir / "script.json").write_text("{}", encoding="utf-8")

    with pytest.raises(ColabWebSocketBlockedError) as exc_info:
        runtime.run_voice(lesson_dir, VoiceRequest("edge"))

    assert ("/usr/local/bin/colab", "stop", "-s", "learn-video") in runner.recorded
    assert f"voice {lesson_dir} --runtime colab --tts edge" in exc_info.value.fallback_command


def test_is_websocket_permission_error_detects_known_signatures() -> None:
    assert is_websocket_permission_error("WebSocketConnectionClosedException: Connection is already closed.")
    assert is_websocket_permission_error("websocket - ERROR - [Errno 13] Permission denied - goodbye")
    assert not is_websocket_permission_error("CUDA out of memory")
