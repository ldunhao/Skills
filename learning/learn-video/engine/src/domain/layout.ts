/**
 * Immutable design tokens & typography loaded via @remotion/google-fonts.
 */

import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { loadFont as loadJetBrainsMono } from "@remotion/google-fonts/JetBrainsMono";

const interFont = loadInter("normal", {
  weights: ["400", "500", "600", "700"],
  subsets: ["latin", "latin-ext"],
});

const jetBrainsMonoFont = loadJetBrainsMono("normal", {
  weights: ["400", "500", "600"],
  subsets: ["latin", "latin-ext"],
});

export const STAGE_WIDTH = 1920;
export const STAGE_HEIGHT = 1080;
export const STAGE_FPS = 30;
export const SAFE_PADDING_PX = 88;

export const FONT_FAMILIES = {
  sans: `${interFont.fontFamily}, system-ui, -apple-system, sans-serif`,
  mono: `${jetBrainsMonoFont.fontFamily}, monospace`,
} as const;

export const STAGE_PALETTE = {
  canvasBackground: "#090e1c",
  gridDot: "rgba(148, 163, 184, 0.14)",
  surface: "#111a30",
  surfaceElevated: "#172340",
  border: "#253559",
  textPrimary: "#f1f5f9",
  textSecondary: "#94a3b8",
  accentBlue: "#38bdf8",
  accentIndigo: "#818cf8",
  benefitGreen: "#34d399",
  costCoral: "#fb7185",
  warningAmber: "#fbbf24",
} as const;
