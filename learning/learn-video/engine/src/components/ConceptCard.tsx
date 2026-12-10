import React, { useLayoutEffect, useRef } from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { STAGE_PALETTE } from "../domain/layout";
import { useSmoothEntrance } from "../domain/motion";

interface ConceptCardProps {
  readonly cardId: string;
  readonly title: string;
  readonly maxHeightPx?: number;
  readonly startFrame?: number;
  readonly accentColor?: string;
  readonly children: React.ReactNode;
}

export const ConceptCard: React.FC<ConceptCardProps> = ({
  cardId,
  title,
  maxHeightPx,
  startFrame = 0,
  accentColor = STAGE_PALETTE.accentBlue,
  children,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const boxRef = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const element = boxRef.current;
    if (!element) {
      return;
    }
    const excessPx = Math.ceil(element.scrollHeight - element.clientHeight);
    if (excessPx > 2) {
      const seconds = (frame / fps).toFixed(2);
      console.warn(`CARD_OVERFLOW t=${seconds} card=${cardId} excess=${excessPx}px`);
    }
  }, [cardId, frame, fps]);

  const progress = useSmoothEntrance(startFrame);

  return (
    <div
      ref={boxRef}
      style={{
        opacity: progress,
        transform: `translateY(${(1 - progress) * 18}px)`,
        backgroundColor: STAGE_PALETTE.surface,
        border: `1.5px solid ${STAGE_PALETTE.border}`,
        borderTop: `4px solid ${accentColor}`,
        borderRadius: 18,
        padding: "26px 30px",
        maxHeight: maxHeightPx,
        overflow: "hidden",
        boxSizing: "border-box",
      }}
    >
      <div style={{ fontSize: 28, fontWeight: 700, marginBottom: 14, color: STAGE_PALETTE.textPrimary }}>
        {title}
      </div>
      <div style={{ fontSize: 24, lineHeight: 1.5, color: STAGE_PALETTE.textSecondary }}>{children}</div>
    </div>
  );
};
