import React from "react";
import { FONT_FAMILIES, STAGE_PALETTE } from "../domain/layout";
import { useSmoothEntrance } from "../domain/motion";

interface CalloutBannerProps {
  readonly badge: string;
  readonly headline: string;
  readonly subtitle?: string;
  readonly startFrame?: number;
  readonly accentColor?: string;
}

export const CalloutBanner: React.FC<CalloutBannerProps> = ({
  badge,
  headline,
  subtitle,
  startFrame = 0,
  accentColor = STAGE_PALETTE.accentBlue,
}) => {
  const progress = useSmoothEntrance(startFrame);

  return (
    <div
      style={{
        opacity: progress,
        transform: `translateY(${(1 - progress) * 20}px)`,
        display: "flex",
        flexDirection: "column",
        gap: 14,
      }}
    >
      <span
        style={{
          alignSelf: "flex-start",
          padding: "6px 14px",
          borderRadius: 999,
          fontSize: 20,
          fontWeight: 600,
          letterSpacing: "0.08em",
          textTransform: "uppercase",
          fontFamily: FONT_FAMILIES.mono,
          color: accentColor,
          backgroundColor: `${accentColor}20`,
          border: `1px solid ${accentColor}55`,
        }}
      >
        {badge}
      </span>
      <h1 style={{ margin: 0, fontSize: 64, fontWeight: 700, lineHeight: 1.12 }}>{headline}</h1>
      {subtitle && (
        <p style={{ margin: 0, fontSize: 30, color: STAGE_PALETTE.textSecondary, maxWidth: 1360 }}>
          {subtitle}
        </p>
      )}
    </div>
  );
};
