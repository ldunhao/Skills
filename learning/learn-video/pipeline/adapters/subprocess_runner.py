"""Subprocess implementation of CommandRunnerPort."""

from __future__ import annotations

import subprocess

from pipeline.ports.command_runner import CommandOutcome, CommandRequest


class SubprocessCommandRunner:
    """Executes OS commands via Python subprocess without shell injection."""

    def execute(self, request: CommandRequest, stdin_text: str = "") -> CommandOutcome:
        completed = subprocess.run(
            list(request.arguments),
            cwd=request.working_directory,
            input=stdin_text if stdin_text else None,
            capture_output=True,
            text=True,
            check=False,
        )
        return CommandOutcome(completed.returncode, (completed.stdout, completed.stderr))
