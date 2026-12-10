"""Unit tests for LessonScript, 5-act tracking, and duration/character budgets."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline.domain.primitives import DomainValidationError, DurationBudget
from pipeline.domain.script import LessonScript, ScriptAct


def test_lesson_script_loads_validates_acts_and_budget(tmp_path: Path) -> None:
    script_file = tmp_path / "script.json"
    script_file.write_text(
        json.dumps(
            {
                "title": "Saga Pattern",
                "sub": "Transações distribuídas sem 2PC",
                "lang": "pt",
                "lines": [
                    {"id": "a1", "act": "summary", "text": "O padrão Saga coordena transações distribuídas.", "concept": True},
                    {"id": "a2", "act": "example", "text": "No pedido, reservamos estoque e cobramos o cartão."},
                    {"id": "a3", "act": "use_cases", "text": "Use em microsserviços com bancos independentes."},
                    {"id": "a4", "act": "tradeoffs", "text": "Você ganha autonomia, mas assume consistência eventual.", "concept": True},
                    {"id": "a5", "act": "closing", "text": "Saga troca bloqueios globais por compensação explícita."},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    script = LessonScript.load(script_file)
    script.validate_for_production(DurationBudget.ten_minutes())

    assert script.lines.missing_acts() == frozenset()
    assert script.lines.concept_pause_count() == 2
    assert script.estimated_duration().rounded(1) < 60.0


def test_script_rejects_duplicate_line_ids_and_oversized_text(tmp_path: Path) -> None:
    duplicate_file = tmp_path / "dup.json"
    duplicate_file.write_text(
        json.dumps(
            {
                "title": "Dup",
                "lang": "en",
                "lines": [
                    {"id": "a1", "act": ScriptAct.SUMMARY.value, "text": "First line."},
                    {"id": "a1", "act": ScriptAct.CLOSING.value, "text": "Duplicate id."},
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(DomainValidationError):
        LessonScript.load(duplicate_file)

    huge_file = tmp_path / "huge.json"
    huge_file.write_text(
        json.dumps(
            {
                "title": "Huge",
                "lang": "en",
                "lines": [{"id": "a1", "act": "summary", "text": "word " * 2500}],
            }
        ),
        encoding="utf-8",
    )
    huge_script = LessonScript.load(huge_file)
    with pytest.raises(DomainValidationError):
        huge_script.validate_for_production(DurationBudget.ten_minutes())
