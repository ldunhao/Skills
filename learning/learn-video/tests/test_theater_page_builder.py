"""Unit tests for the original HTML5 TheaterPageBuilder."""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.adapters.html.theater_page_builder import TheaterPageBuilder


def test_theater_page_builder_generates_escaped_html_with_sorted_concepts(tmp_path: Path) -> None:
    (tmp_path / "script.json").write_text(
        json.dumps(
            {
                "title": "CQRS & <Event> Sourcing",
                "sub": "Separação de leitura e escrita",
                "lang": "pt",
                "lines": [
                    {"id": "a1", "act": "summary", "text": "CQRS separa leitura e escrita."},
                    {"id": "a2", "act": "tradeoffs", "text": "Eventual consistency traz complexidade."},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tmp_path / "words.json").write_text(
        json.dumps(
            [
                {"w": "CQRS", "t": 0.4, "line": "a1"},
                {"w": "separa", "t": 0.8, "line": "a1"},
                {"w": "leitura", "t": 1.2, "line": "a1"},
                {"w": "Eventual", "t": 5.0, "line": "a2"},
                {"w": "consistency", "t": 5.5, "line": "a2"},
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "anchors.json").write_text(json.dumps({"a1": 0.4, "a2": 5.0, "end": 12.5}), encoding="utf-8")
    (tmp_path / "page.json").write_text(
        json.dumps(
            {
                "summary": "Separa modelos de leitura e escrita.",
                "chapters": [
                    {"at": "CQRS separa", "label": "Resumo"},
                    {"at": "Eventual consistency", "label": "Tradeoffs"},
                ],
                "concepts": [
                    {"at": "Eventual consistency", "term": "Eventual Consistency", "definition": "Leitura atrasa."},
                    {"at": "CQRS separa", "term": "CQRS", "definition": "Modelos distintos."},
                ],
                "quiz": [
                    {
                        "question": "Qual o principal ônus?",
                        "options": ["Consistência eventual", "Menos código"],
                        "correctIndex": 0,
                        "explanation": "Projeções assíncronas introduzem atraso.",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    output_html = TheaterPageBuilder(tmp_path).build()
    content = output_html.read_text(encoding="utf-8")

    assert output_html.name == "video.html"
    assert "CQRS &amp; &lt;Event&gt; Sourcing" in content
    assert content.index('"term": "CQRS"') < content.index('"term": "Eventual Consistency"')
