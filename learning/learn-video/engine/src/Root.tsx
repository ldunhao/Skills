import React from "react";
import { Composition } from "remotion";
import { STAGE_FPS, STAGE_HEIGHT, STAGE_WIDTH } from "./domain/layout";
import { ACTIVE_LESSON } from "./lesson/lessonRegistry";

export const Root: React.FC = () => {
  const durationInFrames = Math.max(STAGE_FPS, Math.ceil(ACTIVE_LESSON.durationSeconds * STAGE_FPS));
  return (
    <>
      <Composition
        id="Stage"
        component={ACTIVE_LESSON.StageComponent}
        durationInFrames={durationInFrames}
        fps={STAGE_FPS}
        width={STAGE_WIDTH}
        height={STAGE_HEIGHT}
      />
      <Composition
        id="Poster"
        component={ACTIVE_LESSON.PosterComponent}
        durationInFrames={1}
        fps={STAGE_FPS}
        width={STAGE_WIDTH}
        height={STAGE_HEIGHT}
      />
    </>
  );
};
