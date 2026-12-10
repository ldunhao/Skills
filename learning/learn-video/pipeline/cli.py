"""Thin CLI composition root for the learn-video pipeline."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from pipeline.adapters.colab.colab_bootstrapper import ColabBootstrapper
from pipeline.adapters.colab.colab_cli_client import ColabCliClient
from pipeline.adapters.colab.colab_runtime import ColabExecutionRuntime, ColabRuntimeDependencies
from pipeline.adapters.colab.network_preflight import (
    ColabWebSocketBlockedError,
    EXIT_CODE_TERMINAL_FALLBACK,
)
from pipeline.adapters.colab.notebook_generator import ColabNotebookGenerator
from pipeline.adapters.html.theater_page_builder import TheaterPageBuilder
from pipeline.adapters.local.local_runtime import LocalExecutionRuntime
from pipeline.adapters.subprocess_runner import SubprocessCommandRunner
from pipeline.application.session_orchestrator import (
    RenderWithTeardownUseCase,
    ReviewSessionUseCase,
    VoiceSessionUseCase,
)
from pipeline.domain.primitives import GpuAccelerator, LessonSlug, SessionName, VoiceName
from pipeline.domain.script import LessonScript
from pipeline.ports.runtime import ExecutionRuntimePort, RuntimeSettings, VoiceRequest

SKILL_ROOT = Path(__file__).resolve().parent.parent


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="learn-video",
        description="Colab Pro GPU-accelerated learning video pipeline.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    setup_cmd = subparsers.add_parser("setup", help="Verify Colab Pro CLI or local tools.")
    setup_cmd.add_argument("--local", action="store_true", help="Check local fallback tools.")

    start_cmd = subparsers.add_parser("start", help="Provision and bootstrap a Colab GPU session.")
    start_cmd.add_argument("--gpu", default="L4", help="Accelerator: L4 (default), T4, A100, G4, CPU.")
    start_cmd.add_argument("--high-mem", action="store_true", help="Request high-RAM VM where eligible.")
    start_cmd.add_argument("--session", default="learn-video", help="Colab session name.")
    start_cmd.add_argument("--no-drive-cache", action="store_true", help="Run stateless without Drive cache.")
    start_cmd.add_argument(
        "--lesson",
        type=Path,
        default=None,
        help="Optional lesson directory used to format host-terminal fallback commands if IPv6 is blocked.",
    )

    validate_cmd = subparsers.add_parser("validate", help="Validate script.json acts & 10-minute budget.")
    validate_cmd.add_argument("lesson_dir", type=Path)

    voice_cmd = subparsers.add_parser("voice", help="Synthesize narration and align word timestamps.")
    voice_cmd.add_argument("lesson_dir", type=Path)
    _add_runtime_flags(voice_cmd)
    voice_cmd.add_argument("--tts", choices=("edge", "kokoro"), default="edge")
    voice_cmd.add_argument("--voice", default="")

    enrich_cmd = subparsers.add_parser("enrich", help="Generate page.json using Colab Pro google.colab.ai.")
    enrich_cmd.add_argument("lesson_dir", type=Path)
    _add_runtime_flags(enrich_cmd)

    review_cmd = subparsers.add_parser("review", help="Run TS, overflow, blink, freeze checks & strips.")
    review_cmd.add_argument("lesson_dir", type=Path)
    _add_runtime_flags(review_cmd)

    render_cmd = subparsers.add_parser("render", help="Render 1080p video.mp4 + poster.jpg and stop Colab.")
    render_cmd.add_argument("lesson_dir", type=Path)
    _add_runtime_flags(render_cmd)
    render_cmd.add_argument("--keep", action="store_true", help="Keep Colab VM running after render.")

    page_cmd = subparsers.add_parser("page", help="Build interactive HTML5 theater page video.html.")
    page_cmd.add_argument("lesson_dir", type=Path)

    nb_cmd = subparsers.add_parser("notebook", help="Export VS Code Colab companion notebook (.ipynb).")
    nb_cmd.add_argument("lesson_dir", type=Path)

    stop_cmd = subparsers.add_parser("stop", help="Stop active Colab session to protect compute units.")
    stop_cmd.add_argument("--session", default="learn-video")

    subparsers.add_parser("usage", help="Display current Colab Pro compute-unit quota and burn rate.")
    return parser


def _add_runtime_flags(command: argparse.ArgumentParser) -> None:
    default_runtime = "local" if os.environ.get("LEARN_VIDEO_IN_COLAB") == "1" else "colab"
    command.add_argument("--runtime", choices=("colab", "local"), default=default_runtime)
    command.add_argument("--gpu", default="L4")
    command.add_argument("--high-mem", action="store_true")
    command.add_argument("--session", default="learn-video")


def _build_runtime(args: argparse.Namespace) -> ExecutionRuntimePort:
    runner = SubprocessCommandRunner()
    if getattr(args, "runtime", "colab") == "local":
        return LocalExecutionRuntime(runner, SKILL_ROOT)
    client = ColabCliClient.default(runner)
    bootstrapper = ColabBootstrapper(client, SKILL_ROOT)
    settings = RuntimeSettings(
        SessionName(getattr(args, "session", "learn-video")),
        GpuAccelerator(getattr(args, "gpu", "L4"), getattr(args, "high_mem", False)),
    )
    return ColabExecutionRuntime(ColabRuntimeDependencies(client, bootstrapper), settings)


def _dispatch(args: argparse.Namespace) -> int:
    runner = SubprocessCommandRunner()
    command = args.command

    if command == "setup":
        return _handle_setup(args, runner)
    if command == "usage":
        print(ColabCliClient.default(runner).show_usage())
        return 0
    if command == "stop":
        print(ColabCliClient.default(runner).stop_session(SessionName(args.session)))
        return 0
    if command == "validate":
        return _handle_validate(args.lesson_dir)
    if command == "page":
        output = TheaterPageBuilder(args.lesson_dir.resolve()).build()
        print(f"ok: built {output}")
        return 0
    if command == "notebook":
        lesson_dir = args.lesson_dir.resolve()
        notebook_path = ColabNotebookGenerator(LessonSlug(lesson_dir.name)).write_notebook(lesson_dir)
        print(f"ok: wrote VS Code Colab notebook {notebook_path}")
        return 0

    runtime = _build_runtime(args)
    if command == "start":
        lesson_dir = args.lesson.resolve() if args.lesson is not None else None
        if isinstance(runtime, ColabExecutionRuntime):
            print(runtime.start(enable_drive_cache=not args.no_drive_cache, lesson_directory=lesson_dir))
            return 0
        print(runtime.start(enable_drive_cache=not args.no_drive_cache))
        return 0
    if command == "voice":
        voice_override = VoiceName(args.voice) if args.voice else None
        request = VoiceRequest(args.tts, voice_override)
        print(VoiceSessionUseCase(runtime, request).execute(args.lesson_dir.resolve()))
        return 0
    if command == "enrich":
        print(runtime.run_enrich(args.lesson_dir.resolve()))
        return 0
    if command == "review":
        passed, report = ReviewSessionUseCase(runtime).execute(args.lesson_dir.resolve())
        print(report)
        return 0 if passed else 1
    if command == "render":
        print(RenderWithTeardownUseCase(runtime, args.keep).execute(args.lesson_dir.resolve()))
        return 0
    return 1


def _handle_setup(args: argparse.Namespace, runner: SubprocessCommandRunner) -> int:
    if args.local:
        print(LocalExecutionRuntime(runner, SKILL_ROOT).start(enable_drive_cache=False))
        return 0
    version_output = ColabCliClient.default(runner).verify_available()
    print(f"ok: google-colab-cli ready ({version_output.strip()})")
    return 0


def _handle_validate(lesson_dir: Path) -> int:
    from pipeline.domain.primitives import DurationBudget

    script = LessonScript.load(lesson_dir.resolve() / "script.json")
    script.validate_for_production(DurationBudget.ten_minutes())
    missing = script.lines.missing_acts()
    if missing:
        names = ", ".join(sorted(act.value for act in missing))
        print(f"warning: script is missing pedagogical acts: {names}")
    print(
        f"ok: '{script.title()}' — {script.lines.total_characters()} chars, "
        f"~{script.estimated_duration().rounded(1)}s estimated (<= 600s cap)"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _dispatch(args)
    except ColabWebSocketBlockedError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_CODE_TERMINAL_FALLBACK


if __name__ == "__main__":
    sys.exit(main())
