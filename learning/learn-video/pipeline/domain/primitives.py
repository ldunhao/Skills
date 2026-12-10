"""Domain primitives wrapped as immutable Value Objects."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,80}$")
NORMALIZE_PATTERN = re.compile(r"[^a-z0-9]")

KOKORO_LANGUAGE_CODES: dict[str, str] = {
    "pt": "p",
    "en": "a",
    "es": "e",
    "fr": "f",
    "it": "i",
    "ja": "j",
    "zh": "z",
    "hi": "h",
}

DEFAULT_KOKORO_VOICES: dict[str, str] = {
    "pt": "pm_alex",
    "en": "am_michael",
    "es": "em_alex",
    "fr": "ff_siwis",
}

DEFAULT_EDGE_VOICES: dict[str, str] = {
    "pt": "pt-BR-ThalitaMultilingualNeural",
    "en": "en-US-AndrewMultilingualNeural",
    "es": "es-ES-AlvaroNeural",
    "fr": "fr-FR-HenriNeural",
}

SUPPORTED_ACCELERATORS: frozenset[str] = frozenset({"L4", "T4", "A100", "G4", "CPU"})
HIGH_MEMORY_ELIGIBLE: frozenset[str] = frozenset({"CPU", "T4", "A100"})


class DomainValidationError(ValueError):
    """Raised when a domain invariant is violated."""


class DurationLimitExceededError(DomainValidationError):
    """Raised when lesson audio or script exceeds the hard 10-minute budget."""


@dataclass(frozen=True)
class LessonSlug:
    """Validated filesystem-safe identifier for a lesson."""

    raw_value: str

    def __post_init__(self) -> None:
        if not SLUG_PATTERN.match(self.raw_value):
            raise DomainValidationError(
                f"Invalid lesson slug '{self.raw_value}'. Use lowercase alphanumeric, '-' or '_'."
            )

    def as_directory_name(self) -> str:
        return self.raw_value


@dataclass(frozen=True)
class SessionName:
    """Validated Colab session name."""

    raw_value: str

    def __post_init__(self) -> None:
        if not SLUG_PATTERN.match(self.raw_value):
            raise DomainValidationError(f"Invalid Colab session name '{self.raw_value}'.")

    def as_cli_value(self) -> str:
        return self.raw_value


@dataclass(frozen=True)
class LineIdentifier:
    """Unique identifier for a spoken narration line."""

    raw_value: str

    def __post_init__(self) -> None:
        if not self.raw_value.strip():
            raise DomainValidationError("Line identifier cannot be empty.")

    def as_key(self) -> str:
        return self.raw_value


@dataclass(frozen=True)
class SpokenText:
    """Single sentence written for spoken narration."""

    raw_value: str

    def __post_init__(self) -> None:
        if not self.raw_value.strip():
            raise DomainValidationError("Spoken text cannot be empty.")

    def character_count(self) -> int:
        return len(self.raw_value.strip())

    def word_tokens(self) -> tuple[str, ...]:
        return tuple(token for token in self.raw_value.split() if token)

    def as_narration_line(self) -> str:
        return self.raw_value.strip()


@dataclass(frozen=True)
class LanguageCode:
    """ISO-639-1 language code controlling narration and alignment."""

    raw_value: str

    def __post_init__(self) -> None:
        normalized = self.raw_value.lower().strip()
        if normalized not in KOKORO_LANGUAGE_CODES:
            supported = ", ".join(sorted(KOKORO_LANGUAGE_CODES))
            raise DomainValidationError(f"Unsupported language '{self.raw_value}'. Supported: {supported}.")
        object.__setattr__(self, "raw_value", normalized)

    def kokoro_pipeline_code(self) -> str:
        return KOKORO_LANGUAGE_CODES[self.raw_value]

    def default_kokoro_voice(self) -> VoiceName:
        return VoiceName(DEFAULT_KOKORO_VOICES.get(self.raw_value, "am_michael"))

    def default_edge_voice(self) -> VoiceName:
        return VoiceName(DEFAULT_EDGE_VOICES.get(self.raw_value, "en-US-AndrewNeural"))

    def as_iso_code(self) -> str:
        return self.raw_value


@dataclass(frozen=True)
class VoiceName:
    """Narrator voice identifier."""

    raw_value: str

    def __post_init__(self) -> None:
        if not self.raw_value.strip():
            raise DomainValidationError("Voice name cannot be empty.")

    def as_parameter(self) -> str:
        return self.raw_value.strip()


@dataclass(frozen=True)
class TimestampSeconds:
    """Non-negative point or span in time measured in seconds."""

    seconds: float

    def __post_init__(self) -> None:
        if self.seconds < 0.0:
            raise DomainValidationError(f"Timestamp cannot be negative: {self.seconds}.")

    def exceeds(self, limit: TimestampSeconds) -> bool:
        return self.seconds > limit.seconds

    def shifted_by(self, delta: TimestampSeconds) -> TimestampSeconds:
        return TimestampSeconds(round(self.seconds + delta.seconds, 3))

    def gap_until(self, later: TimestampSeconds) -> TimestampSeconds:
        difference = max(0.0, later.seconds - self.seconds)
        return TimestampSeconds(difference)

    def midpoint_to(self, later: TimestampSeconds) -> TimestampSeconds:
        return TimestampSeconds((self.seconds + later.seconds) / 2.0)

    def sample_index(self, sample_rate: int) -> int:
        return int(self.seconds * sample_rate)

    def rounded(self, decimals: int) -> float:
        return round(self.seconds, decimals)


@dataclass(frozen=True)
class DurationBudget:
    """Enforces the strict 10-minute upper limit on lessons."""

    maximum_seconds: TimestampSeconds

    @classmethod
    def ten_minutes(cls) -> DurationBudget:
        return cls(TimestampSeconds(600.0))

    def assert_within_budget(self, actual: TimestampSeconds) -> None:
        if actual.exceeds(self.maximum_seconds):
            raise DurationLimitExceededError(
                f"Lesson duration {actual.rounded(1)}s exceeds maximum {self.maximum_seconds.rounded(0)}s."
            )


@dataclass(frozen=True)
class NarrationPhrase:
    """Normalized phrase used to anchor visual beats and chapters to speech."""

    raw_value: str

    def __post_init__(self) -> None:
        if not self.normalized_tokens():
            raise DomainValidationError(f"Narration phrase '{self.raw_value}' contains no searchable tokens.")

    def normalized_tokens(self) -> tuple[str, ...]:
        tokens = (self.normalize_word(part) for part in self.raw_value.split())
        return tuple(token for token in tokens if token)

    @staticmethod
    def normalize_word(raw_word: str) -> str:
        decomposed = unicodedata.normalize("NFD", raw_word.lower())
        return NORMALIZE_PATTERN.sub("", decomposed)


@dataclass(frozen=True)
class GpuAccelerator:
    """Colab hardware accelerator selection (L4 default for best Pro cost/performance)."""

    variant: str
    high_memory: bool = False

    def __post_init__(self) -> None:
        upper_variant = self.variant.upper().strip()
        if upper_variant not in SUPPORTED_ACCELERATORS:
            allowed = ", ".join(sorted(SUPPORTED_ACCELERATORS))
            raise DomainValidationError(f"Unsupported accelerator '{self.variant}'. Allowed: {allowed}.")
        object.__setattr__(self, "variant", upper_variant)

    def cli_arguments(self) -> tuple[str, ...]:
        arguments = self._accelerator_flag()
        if self.high_memory and self.variant in HIGH_MEMORY_ELIGIBLE:
            return arguments + ("--high-mem",)
        return arguments

    def label(self) -> str:
        if self.high_memory and self.variant in HIGH_MEMORY_ELIGIBLE:
            return f"{self.variant} (high-mem)"
        return self.variant

    def _accelerator_flag(self) -> tuple[str, ...]:
        if self.variant == "CPU":
            return ()
        return ("--gpu", self.variant)
