import React from "react";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { STAGE_PALETTE } from "../domain/layout";
import { SMOOTH_SPRING_CONFIG } from "../domain/motion";

export interface TradeoffItem {
  readonly text: string;
  readonly revealFrame: number;
}

interface TradeoffMatrixProps {
  readonly benefitsTitle: string;
  readonly costsTitle: string;
  readonly benefits: readonly TradeoffItem[];
  readonly costs: readonly TradeoffItem[];
}

export const TradeoffMatrix: React.FC<TradeoffMatrixProps> = ({
  benefitsTitle,
  costsTitle,
  benefits,
  costs,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const renderColumn = (
    heading: string,
    items: readonly TradeoffItem[],
    color: string,
    icon: React.ReactNode,
  ) => (
    <div
      style={{
        flex: 1,
        backgroundColor: STAGE_PALETTE.surface,
        border: `1.5px solid ${STAGE_PALETTE.border}`,
        borderTop: `5px solid ${color}`,
        borderRadius: 18,
        padding: "28px 32px",
        display: "flex",
        flexDirection: "column",
        gap: 18,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 12, fontSize: 30, fontWeight: 700, color }}>
        {icon}
        <span>{heading}</span>
      </div>
      {items.map((item) => {
        const progress = spring({
          frame: Math.max(0, frame - item.revealFrame),
          fps,
          config: SMOOTH_SPRING_CONFIG,
        });
        return (
          <div
            key={item.text}
            style={{
              opacity: progress,
              transform: `translateX(${(1 - progress) * 16}px)`,
              backgroundColor: STAGE_PALETTE.surfaceElevated,
              borderLeft: `4px solid ${color}`,
              borderRadius: 10,
              padding: "16px 20px",
              fontSize: 24,
              color: STAGE_PALETTE.textPrimary,
              lineHeight: 1.4,
            }}
          >
            {item.text}
          </div>
        );
      })}
    </div>
  );

  return (
    <div style={{ display: "flex", gap: 32, width: "100%" }}>
      {renderColumn(benefitsTitle, benefits, STAGE_PALETTE.benefitGreen, <CheckCircle2 size={32} />)}
      {renderColumn(costsTitle, costs, STAGE_PALETTE.costCoral, <AlertTriangle size={32} />)}
    </div>
  );
};
