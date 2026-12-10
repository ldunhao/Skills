"""Command runner port enabling deterministic testing without live subprocesses."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class CommandOutcome:
    """Result returned by an external command execution."""

    exit_code: int
    streams: tuple[str, str]

    def succeeded(self) -> bool:
        return self.exit_code == 0

    def stdout(self) -> str:
        return self.streams[0]

    def stderr(self) -> str:
        return self.streams[1]

    def combined_output(self) -> str:
        return f"{self.stdout()}\n{self.stderr()}".strip()


@dataclass(frozen=True)
class CommandRequest:
    """Immutable command invocation specification."""

    arguments: tuple[str, ...]
    working_directory: Path | None = None


class CommandRunnerPort(Protocol):
    """Port for running shell/CLI commands."""

    def execute(self, request: CommandRequest, stdin_text: str = "") -> CommandOutcome:
        """Execute a command and return its outcome without raising on non-zero exit."""
