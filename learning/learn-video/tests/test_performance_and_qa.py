"""Unit tests for fast Remotion preview/final flags and calibrated blink detection."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from pipeline.adapters.local.quality_inspector import FrameQualityInspector
from pipeline.adapters.local.remotion_runner import PREVIEW_FRAME_STEP, RemotionRunner
from pipeline.adapters.subprocess_runner import SubprocessCommandRunner


def test_remotion_runner_uses_fast_preview_and_parallel_final_flags(tmp_path: Path) -> None:
    runner = RemotionRunner(SubprocessCommandRunner(), tmp_path)
    preview_args = runner._build_render_args("Stage", tmp_path / "preview.mp4", "4000", preview=True)
    final_args = runner._build_render_args("Stage", tmp_path / "video.mp4", "4000", preview=False)

    assert f"--every-nth-frame={PREVIEW_FRAME_STEP}" in preview_args
    assert "--x264-preset=ultrafast" in preview_args
    assert "--crf=28" in preview_args
    assert "--hardware-acceleration=if-possible" in preview_args

    assert "--x264-preset=fast" in final_args
    assert "--crf=20" in final_args
    assert "--every-nth-frame=3" not in final_args


def test_blink_detector_ignores_minor_jitter_and_catches_real_flash() -> None:
    baseline = np.full((108, 192), 20.0, dtype=np.float32)
    minor_jitter = baseline.copy()
    minor_jitter[0:4, 0:4] = 32.0  # tiny 0.07% anti-aliasing jitter -> must NOT trigger

    jitter_sequence = np.stack([baseline, minor_jitter, baseline, baseline, baseline])
    assert FrameQualityInspector._scan_blink_frames(jitter_sequence, fps=30.0, frame_step=3) == []

    real_flash = baseline.copy()
    real_flash[0:40, 0:60] = 220.0  # ~11.5% bright flash disappearing after 1 frame -> MUST trigger
    flash_sequence = np.stack([baseline, baseline, real_flash, baseline, baseline, baseline])
    hits = FrameQualityInspector._scan_blink_frames(flash_sequence, fps=30.0, frame_step=3)
    assert len(hits) == 1
    assert hits[0] == round((2 / 30.0) * 3, 2)
