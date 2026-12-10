/**
 * Starter 5-act Remotion scene template.
 * Copy to <lesson-dir>/scenes.tsx and anchor every beat using `timeline.frameAt("exact phrase")`.
 */

import React from "react";
import { useCurrentFrame } from "remotion";
import { CalloutBanner } from "../components/CalloutBanner";
import { CodeBlock } from "../components/CodeBlock";
import { FlowDiagram } from "../components/FlowDiagram";
import { PosterFrame } from "../components/PosterFrame";
import { StageCanvas } from "../components/StageCanvas";
import { TradeoffMatrix } from "../components/TradeoffMatrix";
import { STAGE_FPS } from "../domain/layout";
import { FrameIndex, RawAnchorMap, RawWordToken, SpeechTimeline } from "../domain/timeline";
import anchorsJson from "../active/anchors.json";
import wordsJson from "../active/words.json";

const anchors = anchorsJson as RawAnchorMap;
const timeline = new SpeechTimeline(wordsJson as readonly RawWordToken[], STAGE_FPS);

export const Poster: React.FC = () => (
  <PosterFrame
    badge="Learn Video"
    title="Lesson Title"
    subtitle="Core concept, concrete example, real use cases, and tradeoffs."
  />
);

export const Stage: React.FC = () => {
  const currentFrame = new FrameIndex(useCurrentFrame());
  const actTwoStart = timeline.frameAt("step one");
  const actThreeStart = timeline.frameAt("tradeoffs");

  const showSummary = currentFrame.isBefore(actTwoStart);
  const showExample = currentFrame.isAtOrAfter(actTwoStart) && currentFrame.isBefore(actThreeStart);
  const showTradeoffs = currentFrame.isAtOrAfter(actThreeStart);

  return (
    <StageCanvas>
      <div style={{ height: "100%", display: "flex", flexDirection: "column", justifyContent: "center", gap: 40 }}>
        {showSummary && (
          <CalloutBanner
            badge="Act 1 · Summary"
            headline="Replace with lesson title"
            subtitle="Replace with concise summary grounded in script.json."
          />
        )}
        {showExample && (
          <>
            <FlowDiagram
              activeIndex={0}
              steps={[
                { label: "Step 1", detail: "Incoming request", revealFrame: actTwoStart.asNumber() },
                { label: "Step 2", detail: "State transition", revealFrame: actTwoStart.offsetBy(20).asNumber() },
              ]}
            />
            <CodeBlock
              filename="example.ts"
              lines={["export async function execute() {", "  return applyStep();", "}"]}
              highlightedLines={[2]}
              startFrame={actTwoStart.offsetBy(15).asNumber()}
            />
          </>
        )}
        {showTradeoffs && (
          <TradeoffMatrix
            benefitsTitle="Benefits"
            costsTitle="Costs & Downsides"
            benefits={[{ text: "Clear gain", revealFrame: actThreeStart.asNumber() }]}
            costs={[{ text: "Real complexity/latency cost", revealFrame: actThreeStart.offsetBy(20).asNumber() }]}
          />
        )}
      </div>
    </StageCanvas>
  );
};

export const DURATION_SECONDS = anchors.end ?? 10;
