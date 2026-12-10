import React from "react";
import anchorsJson from "../active/anchors.json";
import wordsJson from "../active/words.json";
import { Poster, Stage } from "../active/activeScene";
import { STAGE_FPS } from "../domain/layout";
import { RawAnchorMap, RawWordToken, SpeechTimeline } from "../domain/timeline";

export interface ActiveLessonContract {
  readonly durationSeconds: number;
  readonly timeline: SpeechTimeline;
  readonly StageComponent: React.FC;
  readonly PosterComponent: React.FC;
}

const anchors = anchorsJson as RawAnchorMap;
const words = wordsJson as readonly RawWordToken[];

export const ACTIVE_LESSON: ActiveLessonContract = {
  durationSeconds: anchors.end ?? 10,
  timeline: new SpeechTimeline(words, STAGE_FPS),
  StageComponent: Stage,
  PosterComponent: Poster,
};
