"""IPv6/WebSocket preflight and host-terminal fallback for sandboxed shells.

google-colab-cli uses websocket-client for `colab exec`. When DNS returns an
IPv6 (AF_INET6) address first and the local sandbox/firewall blocks IPv6 with
EACCES (PermissionError), websocket-client aborts immediately instead of
falling back to IPv4 (unlike urllib3).

This module detects that condition BEFORE provisioning a Colab GPU VM (0
compute units spent), guarantees session teardown if a WebSocket failure occurs
mid-flight, and emits a copy-pasteable command for the user's host terminal.
"""

from __future__ import annotations

import errno
import shlex
import socket
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

COLAB_PROBE_HOST = "colab.research.google.com"
COLAB_PROBE_PORT = 443
EXIT_CODE_TERMINAL_FALLBACK = 2


class ColabWebSocketBlockedError(RuntimeError):
    """Raised when Colab WebSocket execution is blocked (e.g. IPv6 EACCES)."""

    def __init__(self, reason: str, fallback_command: str) -> None:
        self.reason = reason
        self.fallback_command = fallback_command
        message = (
            f"✗ Colab WebSocket blocked in this shell ({reason}).\n"
            "  Compute units protected: no active Colab VM was left running.\n"
            "  Run this command in your host terminal, then resume here:\n\n"
            f"  {fallback_command}"
        )
        super().__init__(message)


def is_websocket_permission_error(output: str) -> bool:
    """Detect google-colab-cli WebSocket EACCES / closed-connection failures."""
    lowered = output.lower()
    if "websocketconnectionclosedexception" in lowered:
        return True
    if "[errno 13] permission denied" in lowered:
        return True
    return "websocket" in lowered and "permission denied" in lowered


def probe_ipv6_eacces(
    host: str = COLAB_PROBE_HOST,
    port: int = COLAB_PROBE_PORT,
    timeout: float = 2.0,
) -> bool:
    """Return True when DNS resolves IPv6 first and IPv6 connect() fails with EACCES."""
    try:
        entries = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM, socket.SOL_TCP)
    except OSError:
        return False

    if not entries or entries[0][0] != socket.AF_INET6:
        return False

    family, socktype, proto, _, address = entries[0]
    sock = socket.socket(family, socktype, proto)
    sock.settimeout(timeout)
    try:
        sock.connect(address)
        return False
    except PermissionError:
        return True
    except OSError as exc:
        return exc.errno == errno.EACCES
    finally:
        sock.close()


def build_terminal_fallback_command(
    skill_root: Path,
    stage: str,
    gpu: str = "L4",
    lesson_dir: Path | None = None,
    tts: str = "edge",
    voice: str = "",
    enable_drive_cache: bool = True,
) -> str:
    """Format a ready-to-run shell command for the user's host terminal."""
    root_q = shlex.quote(str(skill_root))
    lesson_q = shlex.quote(str(lesson_dir)) if lesson_dir is not None else "<lesson-dir>"
    gpu_q = shlex.quote(gpu)
    drive_flag = "" if enable_drive_cache else " --no-drive-cache"
    start_cmd = f"python3 -m pipeline.cli start --gpu {gpu_q}{drive_flag}"

    if stage in ("start", "voice"):
        tts_q = shlex.quote(tts)
        voice_flag = f" --voice {shlex.quote(voice)}" if voice else ""
        voice_cmd = f"python3 -m pipeline.cli voice {lesson_q} --runtime colab --tts {tts_q}{voice_flag}"
        enrich_cmd = f"(python3 -m pipeline.cli enrich {lesson_q} --runtime colab || true)"
        return f"cd {root_q} && {start_cmd} && {voice_cmd} && {enrich_cmd}"

    if stage == "enrich":
        return f"cd {root_q} && {start_cmd} && python3 -m pipeline.cli enrich {lesson_q} --runtime colab"

    if stage == "review":
        return f"cd {root_q} && {start_cmd} && python3 -m pipeline.cli review {lesson_q} --runtime colab"

    if stage == "render":
        return f"cd {root_q} && {start_cmd} && python3 -m pipeline.cli render {lesson_q} --runtime colab"

    return f"cd {root_q} && {start_cmd}"


@dataclass(frozen=True)
class ColabWebSocketPreflight:
    """Fast preflight check preventing wasted Colab GPU provisioning on IPv6 EACCES."""

    probe: Callable[[], bool] = probe_ipv6_eacces

    def verify_or_raise(
        self,
        skill_root: Path,
        stage: str,
        gpu: str = "L4",
        lesson_dir: Path | None = None,
        tts: str = "edge",
        voice: str = "",
        enable_drive_cache: bool = True,
    ) -> None:
        if not self.probe():
            return
        command = build_terminal_fallback_command(
            skill_root=skill_root,
            stage=stage,
            gpu=gpu,
            lesson_dir=lesson_dir,
            tts=tts,
            voice=voice,
            enable_drive_cache=enable_drive_cache,
        )
        raise ColabWebSocketBlockedError(
            reason="IPv6 connect() returned EACCES (Permission denied); websocket-client cannot fall back to IPv4",
            fallback_command=command,
        )
