import React from "react";
import { AbsoluteFill, Audio, staticFile } from "remotion";
import { FONT_FAMILIES, SAFE_PADDING_PX, STAGE_PALETTE } from "../domain/layout";

interface StageCanvasProps {
  readonly includeAudio?: boolean;
  readonly children: React.ReactNode;
}

export const StageCanvas: React.FC<StageCanvasProps> = ({ includeAudio = true, children }) => (
  <AbsoluteFill
    style={{
      backgroundColor: STAGE_PALETTE.canvasBackground,
      backgroundImage: `radial-gradient(${STAGE_PALETTE.gridDot} 1.5px, transparent 1.5px)`,
      backgroundSize: "36px 36px",
      color: STAGE_PALETTE.textPrimary,
      fontFamily: FONT_FAMILIES.sans,
      padding: SAFE_PADDING_PX,
      boxSizing: "border-box",
    }}
  >
    {includeAudio && <Audio src={staticFile("narration.mp3")} />}
    {children}
  </AbsoluteFill>
);
