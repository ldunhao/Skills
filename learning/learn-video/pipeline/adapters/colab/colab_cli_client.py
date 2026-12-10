"""Typed client wrapping the official google-colab-cli executable with GPU fallback."""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from pipeline.domain.primitives import GpuAccelerator, SessionName
from pipeline.ports.command_runner import CommandOutcome, CommandRequest, CommandRunnerPort


def resolve_colab_binary() -> str:
    override = os.environ.get("COLAB_BIN", "").strip()
    if override:
        return override
    discovered = shutil.which("colab")
    if discovered:
        return discovered
    return str(Path.home() / ".local" / "bin" / "colab")


@dataclass(frozen=True)
class ColabCliClient:
    """Thin, testable wrapper over google-colab-cli commands."""

    runner: CommandRunnerPort
    binary_path: str

    @classmethod
    def default(cls, runner: CommandRunnerPort) -> ColabCliClient:
        return cls(runner, resolve_colab_binary())

    def verify_available(self) -> str:
        outcome = self._invoke(("version",))
        if not outcome.succeeded():
            raise RuntimeError(
                "google-colab-cli not found or broken. Install with: uv tool install google-colab-cli"
            )
        return outcome.combined_output()

    def ensure_session(self, session: SessionName, accelerator: GpuAccelerator) -> str:
        if self._session_is_active(session):
            return f"reusing active Colab session '{session.as_cli_value()}'"
        return self._provision_with_fallback(session, accelerator)

    def mount_drive(self, session: SessionName) -> bool:
        outcome = self._invoke(("drivemount", "-s", session.as_cli_value()))
        return outcome.succeeded()

    def upload_file(self, session: SessionName, local_path: Path, remote_path: str) -> None:
        arguments = ("upload", "-s", session.as_cli_value(), str(local_path), remote_path)
        self._invoke_or_raise(arguments, f"Failed uploading {local_path.name} to Colab")

    def download_file(self, session: SessionName, remote_path: str, local_path: Path) -> bool:
        arguments = ("download", "-s", session.as_cli_value(), remote_path, str(local_path))
        outcome = self._invoke(arguments)
        return outcome.succeeded()

    def execute_bash(self, session: SessionName, bash_script: str) -> CommandOutcome:
        python_wrapper = (
            "import subprocess, sys\n"
            f"result = subprocess.run(['bash', '-lc', {json.dumps(bash_script)}])\n"
            "if result.returncode != 0:\n"
            "    sys.exit(result.returncode)\n"
        )
        return self.execute_python(session, python_wrapper)

    def execute_python(self, session: SessionName, python_code: str) -> CommandOutcome:
        request = CommandRequest((self.binary_path, "exec", "-s", session.as_cli_value(), "--timeout", "0"))
        return self.runner.execute(request, stdin_text=python_code)

    def stop_session(self, session: SessionName) -> str:
        outcome = self._invoke(("stop", "-s", session.as_cli_value()))
        if not outcome.succeeded():
            return f"warning: colab stop returned {outcome.exit_code}: {outcome.combined_output()}"
        return f"ok: stopped Colab session '{session.as_cli_value()}'"

    def show_usage(self) -> str:
        outcome = self._invoke_or_raise(("usage",), "Failed reading Colab compute-unit usage")
        return outcome.combined_output()

    def _provision_with_fallback(self, session: SessionName, requested: GpuAccelerator) -> str:
        candidates = self._fallback_candidates(requested)
        last_error = ""
        for candidate in candidates:
            arguments = ("new", "-s", session.as_cli_value(), *candidate.cli_arguments())
            outcome = self._invoke(arguments)
            if outcome.succeeded():
                return self._format_provision_message(session, requested, candidate)
            last_error = outcome.combined_output()
        raise RuntimeError(f"Failed to provision any Colab runtime ({requested.label()}): {last_error}")

    @staticmethod
    def _fallback_candidates(requested: GpuAccelerator) -> tuple[GpuAccelerator, ...]:
        if requested.variant == "L4":
            return (requested, GpuAccelerator("T4", high_memory=True), GpuAccelerator("T4"))
        if requested.variant in ("A100", "G4"):
            return (requested, GpuAccelerator("L4"), GpuAccelerator("T4", high_memory=True))
        return (requested,)

    @staticmethod
    def _format_provision_message(
        session: SessionName,
        requested: GpuAccelerator,
        allocated: GpuAccelerator,
    ) -> str:
        if allocated == requested:
            return f"provisioned Colab session '{session.as_cli_value()}' ({allocated.label()})"
        return (
            f"provisioned Colab session '{session.as_cli_value()}' ({allocated.label()}) "
            f"[fallback: {requested.label()} unavailable]"
        )

    def _session_is_active(self, session: SessionName) -> bool:
        outcome = self._invoke(("status", "-s", session.as_cli_value()))
        return outcome.succeeded()

    def _invoke(self, sub_arguments: tuple[str, ...]) -> CommandOutcome:
        request = CommandRequest((self.binary_path, *sub_arguments))
        return self.runner.execute(request)

    def _invoke_or_raise(self, sub_arguments: tuple[str, ...], error_prefix: str) -> CommandOutcome:
        outcome = self._invoke(sub_arguments)
        if not outcome.succeeded():
            raise RuntimeError(f"{error_prefix}: {outcome.combined_output()}")
        return outcome
