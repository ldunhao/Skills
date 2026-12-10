"""Original visual quality inspector: box overflow, calibrated blinks, freezes, and strips."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from pipeline.adapters.local.remotion_runner import PREVIEW_FRAME_STEP
from pipeline.domain.quality import FrameIssue, FrameIssues, IssueSeverity, QualityReport
from pipeline.ports.command_runner import CommandRequest, CommandRunnerPort

OVERFLOW_PATTERN = re.compile(r"CARD_OVERFLOW\s+t=([0-9.]+)\s+card=([^\s]+)\s+excess=([0-9]+)px")
FREEZE_PATTERN = re.compile(r"freeze_(?:start|end):\s*([0-9.]+)")
BLINK_WIDTH = 192
BLINK_HEIGHT = 108
BLINK_PIXEL_DELTA = 15.0
BLINK_CHANGED_AREA_RATIO = 0.008
STILL_STRETCH_REAL_SECONDS = 3.0


@dataclass(frozen=True)
class FrameQualityInspector:
    """Checks rendered preview video for overflow, real flashes/blinks, and long freezes."""

    runner: CommandRunnerPort
    preview_frame_step: int = PREVIEW_FRAME_STEP

    def inspect(self, preview_video: Path, render_log: str, strips_directory: Path) -> QualityReport:
        overflow_issues = self._detect_overflows(render_log)
        blink_issues = self._detect_blinks(preview_video)
        freeze_issues = self._detect_freezes(preview_video)
        self._generate_strips(preview_video, strips_directory)

        combined = overflow_issues.merge(blink_issues).merge(freeze_issues)
        return QualityReport(combined, strips_directory)

    @staticmethod
    def _detect_overflows(render_log: str) -> FrameIssues:
        matches = OVERFLOW_PATTERN.findall(render_log)
        issues = tuple(
            FrameIssue(IssueSeverity.BLOCKING, f"Overflow at t={timestamp}s in '{card}' (+{excess}px)")
            for timestamp, card, excess in matches[:10]
        )
        return FrameIssues(issues)

    def _detect_blinks(self, preview_video: Path) -> FrameIssues:
        frames = self._read_grayscale_frames(preview_video)
        if len(frames) < 5:
            return FrameIssues(())
        fps = self._probe_fps(preview_video)
        raw_hits = self._scan_blink_frames(frames, fps, self.preview_frame_step)
        deduplicated = self._deduplicate_hits(raw_hits)
        issues = tuple(
            FrameIssue(IssueSeverity.BLOCKING, f"Suspected visual blink at t={seconds}s")
            for seconds in deduplicated
        )
        return FrameIssues(issues)

    def _detect_freezes(self, preview_video: Path) -> FrameIssues:
        preview_threshold = round(STILL_STRETCH_REAL_SECONDS / max(1, self.preview_frame_step), 2)
        request = CommandRequest(
            (
                "ffmpeg",
                "-hide_banner",
                "-i",
                str(preview_video),
                "-vf",
                f"freezedetect=n=-70dB:d={preview_threshold}",
                "-an",
                "-f",
                "null",
                "-",
            )
        )
        outcome = self.runner.execute(request)
        timestamps = FREEZE_PATTERN.findall(outcome.combined_output())
        pairs = zip(timestamps[0::2], timestamps[1::2])
        issues = tuple(
            FrameIssue(
                IssueSeverity.WARNING,
                f"Still screen stretch: {self._to_real_seconds(start)}s -> {self._to_real_seconds(end)}s",
            )
            for start, end in pairs
        )
        return FrameIssues(issues)

    def _generate_strips(self, preview_video: Path, strips_directory: Path) -> None:
        strips_directory.mkdir(parents=True, exist_ok=True)
        # 2 real frames/sec => 2 * preview_frame_step frames/sec in the sped-up preview container
        extract_fps = 2 * max(1, self.preview_frame_step)
        request = CommandRequest(
            (
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(preview_video),
                "-vf",
                f"fps={extract_fps},scale=384:-1,tile=6x5",
                str(strips_directory / "strip-%02d.png"),
            )
        )
        outcome = self.runner.execute(request)
        if not outcome.succeeded():
            raise RuntimeError(f"Frame strip generation failed: {outcome.stderr()}")

    def _to_real_seconds(self, raw_preview_seconds: str) -> str:
        return f"{float(raw_preview_seconds) * self.preview_frame_step:.1f}"

    @staticmethod
    def _read_grayscale_frames(preview_video: Path) -> np.ndarray:
        raw_bytes = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(preview_video),
                "-vf",
                f"scale={BLINK_WIDTH}:{BLINK_HEIGHT},format=gray",
                "-f",
                "rawvideo",
                "-",
            ],
            capture_output=True,
            check=False,
        ).stdout
        if not raw_bytes:
            return np.empty((0, BLINK_HEIGHT, BLINK_WIDTH), dtype=np.float32)
        return np.frombuffer(raw_bytes, np.uint8).reshape(-1, BLINK_HEIGHT, BLINK_WIDTH).astype(np.float32)

    def _probe_fps(self, preview_video: Path) -> float:
        request = CommandRequest(
            (
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v",
                "-show_entries",
                "stream=r_frame_rate",
                "-of",
                "csv=p=0",
                str(preview_video),
            )
        )
        outcome = self.runner.execute(request)
        ratio = outcome.stdout().strip()
        if "/" not in ratio:
            return float(ratio or 30.0)
        numerator, denominator = ratio.split("/", maxsplit=1)
        return float(numerator) / float(denominator)

    @staticmethod
    def _scan_blink_frames(frames: np.ndarray, fps: float, frame_step: int) -> list[float]:
        hits: list[float] = []
        for index in range(1, len(frames) - 3):
            if FrameQualityInspector._is_blink_at(frames, index):
                hits.append(round((index / fps) * frame_step, 2))
        return hits

    @staticmethod
    def _is_blink_at(frames: np.ndarray, index: int) -> bool:
        previous_diff = FrameQualityInspector._pixel_change_ratio(frames[index], frames[index - 1])
        if previous_diff <= BLINK_CHANGED_AREA_RATIO:
            return False
        for span in (1, 2):
            next_diff = FrameQualityInspector._pixel_change_ratio(frames[index], frames[index + span])
            bridge_diff = FrameQualityInspector._pixel_change_ratio(frames[index - 1], frames[index + span])
            if next_diff > BLINK_CHANGED_AREA_RATIO and bridge_diff < 0.25 * previous_diff:
                return True
        return False

    @staticmethod
    def _pixel_change_ratio(first_frame: np.ndarray, second_frame: np.ndarray) -> float:
        return float(np.mean(np.abs(first_frame - second_frame) > BLINK_PIXEL_DELTA))

    @staticmethod
    def _deduplicate_hits(hits: list[float]) -> tuple[float, ...]:
        filtered: list[float] = []
        for timestamp in hits:
            if not filtered or timestamp - filtered[-1] > 0.35:
                filtered.append(timestamp)
        return tuple(filtered)
