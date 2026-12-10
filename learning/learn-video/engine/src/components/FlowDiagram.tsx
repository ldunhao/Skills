import React from "react";
import { ArrowRight } from "lucide-react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { STAGE_PALETTE } from "../domain/layout";
import { SMOOTH_SPRING_CONFIG } from "../domain/motion";

export interface FlowStep {
  readonly label: string;
  readonly detail: string;
  readonly revealFrame: number;
  readonly accentColor?: string;
}

interface FlowDiagramProps {
  readonly steps: readonly FlowStep[];
  readonly activeIndex?: number;
}

export const FlowDiagram: React.FC<FlowDiagramProps> = ({ steps, activeIndex = -1 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 22, width: "100%" }}>
      {steps.map((step, index) => {
        const progress = spring({
          frame: Math.max(0, frame - step.revealFrame),
          fps,
          config: SMOOTH_SPRING_CONFIG,
        });
        const isActive = index === activeIndex;
        const accent = step.accentColor ?? STAGE_PALETTE.accentBlue;

        return (
          <React.Fragment key={step.label}>
            <div
              style={{
                flex: 1,
                opacity: progress,
                transform: `translateY(${(1 - progress) * 20}px)`,
                backgroundColor: isActive ? STAGE_PALETTE.surfaceElevated : STAGE_PALETTE.surface,
                border: `2px solid ${isActive ? accent : STAGE_PALETTE.border}`,
                borderRadius: 16,
                padding: "24px 22px",
                boxShadow: isActive ? `0 0 28px ${accent}33` : "none",
              }}
            >
              <div style={{ fontSize: 26, fontWeight: 700, color: accent, marginBottom: 8 }}>
                {step.label}
              </div>
              <div style={{ fontSize: 21, color: STAGE_PALETTE.textSecondary, lineHeight: 1.4 }}>
                {step.detail}
              </div>
            </div>
            {index < steps.length - 1 && (
              <div style={{ opacity: progress, color: STAGE_PALETTE.accentBlue }}>
                <ArrowRight size={34} />
              </div>
            )}
          </React.Fragment>
        );
      })}
    </div>
  );
};
