"""Generates a companion Jupyter notebook for VS Code's official Google Colab extension."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pipeline.domain.primitives import LessonSlug


@dataclass(frozen=True)
class ColabNotebookGenerator:
    """Writes a runnable .ipynb for interactive debugging in VS Code + Colab kernel."""

    slug: LessonSlug

    def write_notebook(self, lesson_directory: Path) -> Path:
        destination = lesson_directory / "colab_runner.ipynb"
        notebook = {
            "nbformat": 4,
            "nbformat_minor": 5,
            "metadata": {
                "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                "colab": {"name": f"{self.slug.as_directory_name()}.ipynb", "gpuType": "L4"},
            },
            "cells": list(self._build_cells()),
        }
        destination.write_text(json.dumps(notebook, indent=2, ensure_ascii=False), encoding="utf-8")
        return destination

    def _build_cells(self) -> tuple[dict[str, object], ...]:
        lesson_slug = self.slug.as_directory_name()
        return (
            self._markdown_cell(
                f"# Learn Video — `{lesson_slug}` (VS Code + Google Colab Pro)\n\n"
                "Open this notebook in VS Code, click **Select Kernel → Colab → GPU (L4)**, "
                "and run cells top-to-bottom to inspect or re-render this lesson interactively."
            ),
            self._code_cell(
                "!nvidia-smi\n"
                "import psutil\n"
                "print(f'RAM: {psutil.virtual_memory().total / 1e9:.1f} GB')"
            ),
            self._code_cell(
                "from google.colab import drive\n"
                "drive.mount('/content/drive')\n"
                "import glob, os, site\n"
                "nv_libs = ':'.join(p for r in site.getsitepackages() for p in glob.glob(f'{r}/nvidia/*/lib'))\n"
                "os.environ['LEARN_VIDEO_IN_COLAB'] = '1'\n"
                "os.environ['PYTHONPATH'] = '/content/learn-video'\n"
                "os.environ['HF_HOME'] = '/content/.cache/hf'\n"
                "os.environ['LD_LIBRARY_PATH'] = f\"{nv_libs}:{os.environ.get('LD_LIBRARY_PATH', '')}\"\n"
                "os.environ['REMOTION_CONCURRENCY'] = str(max(2, int((os.cpu_count() or 2) * 0.85)))"
            ),
            self._code_cell(
                f"!python3 -m pipeline.cli voice /content/lessons/{lesson_slug} --runtime local --tts edge\n"
                f"!python3 -m pipeline.cli enrich /content/lessons/{lesson_slug} --runtime local"
            ),
            self._code_cell(
                f"!python3 -m pipeline.cli review /content/lessons/{lesson_slug} --runtime local\n"
                f"!python3 -m pipeline.cli render /content/lessons/{lesson_slug} --runtime local"
            ),
        )

    @staticmethod
    def _markdown_cell(source: str) -> dict[str, object]:
        return {"cell_type": "markdown", "metadata": {}, "source": [line + "\n" for line in source.splitlines()]}

    @staticmethod
    def _code_cell(source: str) -> dict[str, object]:
        return {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [line + "\n" for line in source.splitlines()],
        }
