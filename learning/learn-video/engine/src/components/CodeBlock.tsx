import React from "react";
import { FONT_FAMILIES, STAGE_PALETTE } from "../domain/layout";
import { useSmoothEntrance } from "../domain/motion";

interface CodeBlockProps {
  readonly filename: string;
  readonly lines: readonly string[];
  readonly highlightedLines?: readonly number[];
  readonly startFrame?: number;
}

export const CodeBlock: React.FC<CodeBlockProps> = ({
  filename,
  lines,
  highlightedLines = [],
  startFrame = 0,
}) => {
  const progress = useSmoothEntrance(startFrame);
  const highlighted = new Set(highlightedLines);

  return (
    <div
      style={{
        opacity: progress,
        transform: `scale(${0.97 + progress * 0.03})`,
        backgroundColor: "#0c1324",
        border: `1.5px solid ${STAGE_PALETTE.border}`,
        borderRadius: 16,
        overflow: "hidden",
        fontFamily: FONT_FAMILIES.mono,
      }}
    >
      <div
        style={{
          padding: "12px 20px",
          backgroundColor: STAGE_PALETTE.surfaceElevated,
          borderBottom: `1px solid ${STAGE_PALETTE.border}`,
          fontSize: 20,
          color: STAGE_PALETTE.textSecondary,
        }}
      >
        {filename}
      </div>
      <div style={{ padding: "18px 0", fontSize: 23, lineHeight: 1.6 }}>
        {lines.map((lineText, index) => {
          const lineNumber = index + 1;
          const isHighlighted = highlighted.has(lineNumber);
          return (
            <div
              key={lineNumber}
              style={{
                display: "flex",
                padding: "2px 24px",
                backgroundColor: isHighlighted ? "rgba(56, 189, 248, 0.16)" : "transparent",
                borderLeft: isHighlighted ? `4px solid ${STAGE_PALETTE.accentBlue}` : "4px solid transparent",
                color: isHighlighted ? STAGE_PALETTE.textPrimary : STAGE_PALETTE.textSecondary,
              }}
            >
              <span style={{ width: 42, opacity: 0.45, userSelect: "none" }}>{lineNumber}</span>
              <span style={{ whiteSpace: "pre" }}>{lineText}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
};
