/**
 * Critically damped, overshoot-free entrance animation hook.
 * Monotonically eases 0 -> 1 without bounce so elements never jitter or trigger false blinks.
 */

import { spring, useCurrentFrame, useVideoConfig } from "remotion";

export const SMOOTH_SPRING_CONFIG = {
  damping: 22,
  stiffness: 180,
  overshootClamping: true,
} as const;

export function useSmoothEntrance(startFrame: number): number {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({
    frame: Math.max(0, frame - startFrame),
    fps,
    config: SMOOTH_SPRING_CONFIG,
  });
}
