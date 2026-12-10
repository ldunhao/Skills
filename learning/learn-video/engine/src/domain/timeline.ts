/**
 * Domain timeline Value Objects and First-Class Collection for speech-synced animations.
 * Object Calisthenics: wrapped primitives, no `else`, max 2 fields per class, Tell Don't Ask.
 */

export interface RawWordToken {
  readonly w: string;
  readonly t: number;
  readonly line: string;
}

export type RawAnchorMap = Readonly<Record<string, number>>;

const NON_ALPHANUMERIC = /[^a-z0-9]/g;

function normalizeToken(rawText: string): string {
  return rawText
    .normalize("NFD")
    .toLowerCase()
    .replace(NON_ALPHANUMERIC, "");
}

export class FrameIndex {
  public constructor(private readonly value: number) {}

  public static fromSeconds(seconds: number, framesPerSecond: number): FrameIndex {
    return new FrameIndex(Math.round(seconds * framesPerSecond));
  }

  public asNumber(): number {
    return this.value;
  }

  public isAtOrAfter(other: FrameIndex): boolean {
    return this.value >= other.value;
  }

  public isBefore(other: FrameIndex): boolean {
    return this.value < other.value;
  }

  public offsetBy(deltaFrames: number): FrameIndex {
    return new FrameIndex(this.value + deltaFrames);
  }
}

export class BeatWindow {
  public constructor(
    private readonly startFrame: FrameIndex,
    private readonly endFrame: FrameIndex,
  ) {}

  public isVisibleAt(currentFrame: FrameIndex): boolean {
    return currentFrame.isAtOrAfter(this.startFrame) && currentFrame.isBefore(this.endFrame);
  }

  public localFrame(currentFrame: FrameIndex): number {
    return Math.max(0, currentFrame.asNumber() - this.startFrame.asNumber());
  }

  public fadeOpacity(currentFrame: FrameIndex, transitionFrames = 10): number {
    if (!this.isVisibleAt(currentFrame)) {
      return 0;
    }
    const elapsed = currentFrame.asNumber() - this.startFrame.asNumber();
    const remaining = this.endFrame.asNumber() - currentFrame.asNumber();
    const enterRatio = Math.min(1, elapsed / transitionFrames);
    const exitRatio = Math.min(1, remaining / transitionFrames);
    return Math.max(0, Math.min(enterRatio, exitRatio));
  }
}

export class SpeechTimeline {
  public constructor(
    private readonly words: readonly RawWordToken[],
    private readonly framesPerSecond: number,
  ) {}

  public frameAt(phrase: string): FrameIndex {
    const seconds = this.secondsAt(phrase);
    return FrameIndex.fromSeconds(seconds, this.framesPerSecond);
  }

  public windowBetween(startPhrase: string, endPhrase: string): BeatWindow {
    return new BeatWindow(this.frameAt(startPhrase), this.frameAt(endPhrase));
  }

  public windowUntilEnd(startPhrase: string, totalDurationSeconds: number): BeatWindow {
    const endFrame = FrameIndex.fromSeconds(totalDurationSeconds, this.framesPerSecond);
    return new BeatWindow(this.frameAt(startPhrase), endFrame);
  }

  public secondsAt(phrase: string): number {
    const targetTokens = phrase
      .split(/\s+/)
      .map(normalizeToken)
      .filter((token) => token.length > 0);
    const searchLimit = this.words.length - targetTokens.length;
    for (let startIndex = 0; startIndex <= searchLimit; startIndex += 1) {
      if (this.matchesAt(startIndex, targetTokens)) {
        return this.words[startIndex].t;
      }
    }
    throw new Error(`Narration phrase not found in words.json: "${phrase}"`);
  }

  private matchesAt(startIndex: number, targetTokens: readonly string[]): boolean {
    for (let offset = 0; offset < targetTokens.length; offset += 1) {
      if (normalizeToken(this.words[startIndex + offset].w) !== targetTokens[offset]) {
        return false;
      }
    }
    return true;
  }
}
