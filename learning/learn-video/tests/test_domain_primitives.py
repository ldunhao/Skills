"""Unit tests for domain Value Objects and invariants."""

from __future__ import annotations

import pytest

from pipeline.domain.primitives import (
    DomainValidationError,
    DurationBudget,
    DurationLimitExceededError,
    GpuAccelerator,
    LanguageCode,
    LessonSlug,
    NarrationPhrase,
    TimestampSeconds,
)


def test_lesson_slug_validation() -> None:
    assert LessonSlug("saga-pattern_v2").as_directory_name() == "saga-pattern_v2"
    with pytest.raises(DomainValidationError):
        LessonSlug("Invalid Slug!")


def test_duration_budget_enforces_ten_minute_cap() -> None:
    budget = DurationBudget.ten_minutes()
    budget.assert_within_budget(TimestampSeconds(599.9))
    budget.assert_within_budget(TimestampSeconds(600.0))
    with pytest.raises(DurationLimitExceededError):
        budget.assert_within_budget(TimestampSeconds(600.1))


def test_gpu_accelerator_flags_and_high_mem_eligibility() -> None:
    assert GpuAccelerator("l4", high_memory=True).cli_arguments() == ("--gpu", "L4")
    assert GpuAccelerator("a100", high_memory=True).cli_arguments() == ("--gpu", "A100", "--high-mem")
    assert GpuAccelerator("cpu", high_memory=True).cli_arguments() == ("--high-mem",)
    assert GpuAccelerator("g4").cli_arguments() == ("--gpu", "G4")
    with pytest.raises(DomainValidationError):
        GpuAccelerator("H100")


def test_language_code_defaults_and_phrase_accent_normalization() -> None:
    portuguese = LanguageCode("PT")
    assert portuguese.kokoro_pipeline_code() == "p"
    assert portuguese.default_kokoro_voice().as_parameter() == "pm_alex"
    assert portuguese.default_edge_voice().as_parameter() == "pt-BR-ThalitaMultilingualNeural"

    english = LanguageCode("en")
    assert english.default_edge_voice().as_parameter() == "en-US-AndrewMultilingualNeural"

    phrase = NarrationPhrase("Transação distribuída: padrão Saga!")
    assert phrase.normalized_tokens() == ("transacao", "distribuida", "padrao", "saga")
