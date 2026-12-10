import React from "react";
import { STAGE_PALETTE } from "../domain/layout";
import { CalloutBanner } from "./CalloutBanner";
import { StageCanvas } from "./StageCanvas";

interface PosterFrameProps {
  readonly badge: string;
  readonly title: string;
  readonly subtitle: string;
}

export const PosterFrame: React.FC<PosterFrameProps> = ({ badge, title, subtitle }) => (
  <StageCanvas includeAudio={false}>
    <div
      style={{
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        gap: 28,
      }}
    >
      <CalloutBanner
        badge={badge}
        headline={title}
        subtitle={subtitle}
        startFrame={-30}
        accentColor={STAGE_PALETTE.accentBlue}
      />
    </div>
  </StageCanvas>
);
