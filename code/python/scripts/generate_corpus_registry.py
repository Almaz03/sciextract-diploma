#!/usr/bin/env python3
"""Generate explicit corpus registry for benchmark and manual validation."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
BENCH_DIR = ROOT / "results" / "benchmark"
OUT_BENCHMARK = BENCH_DIR / "benchmark_corpus_119.json"
OUT_RESEARCH = ROOT / "research" / "corpus_selection.md"

MODELS = [
    "gemma-3-12b-it-iq2xs_v2",
    "gemma-3-12b-it-UD-IQ2_M",
    "Qwen2.5-7B-Instruct-IQ2_M",
    "DeepSeek-R1-Distill-Qwen-7B-IQ2_M",
    "gemma-4-E4B-it-UD-IQ2_M",
]


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def tracked_focused_ids(model: str) -> set[str]:
    rel = f"results/benchmark/{model}/focused"
    try:
        output = subprocess.check_output(["git", "ls-files", rel], cwd=ROOT, text=True)
    except Exception:
        output = ""
    return {
        Path(line).stem
        for line in output.splitlines()
        if line.endswith(".json") and not Path(line).stem.startswith("ru_")
    }


def build_english() -> list[dict[str, Any]]:
    metadata = {item["arxiv_id"]: item for item in load_json(ROOT / "data" / "papers_metadata.json")}
    common_ids = set.intersection(*(tracked_focused_ids(model) for model in MODELS))
    common_ids.discard("2604.02276v1")
    common_ids.discard("2603.29643v1")
    rows = []
    for paper_id in sorted(common_ids):
        item = metadata.get(paper_id, {})
        rows.append(
            {
                "paper_id": paper_id,
                "language": "en",
                "title": item.get("title", paper_id),
                "authors": item.get("authors", []),
                "source": "arXiv",
                "url": f"https://arxiv.org/abs/{paper_id}",
                "pdf": f"data/papers/{paper_id}.pdf",
            }
        )
    if len(rows) != 100:
        raise RuntimeError(f"Expected 100 EN benchmark papers, got {len(rows)}")
    return rows


def build_russian() -> list[dict[str, Any]]:
    rows = []
    for item in load_json(ROOT / "data" / "papers_ru" / "metadata.json"):
        paper_id = Path(item["filename"]).stem
        rows.append(
            {
                "paper_id": paper_id,
                "language": "ru",
                "title": item.get("title", paper_id),
                "authors": item.get("authors", ""),
                "source": "КиберЛенинка",
                "url": f"https://cyberleninka.ru/article/n/{paper_id}/pdf",
                "pdf": f"data/papers_ru/{item['filename']}",
            }
        )
    if len(rows) != 20:
        raise RuntimeError(f"Expected 20 RU benchmark papers, got {len(rows)}")
    return rows


def build_manual() -> list[dict[str, Any]]:
    selected = load_json(ROOT / "results" / "manual_validation" / "selected_papers.json")
    rows = []
    for key, language in [("english", "en"), ("russian", "ru")]:
        for item in selected.get(key, []):
            rows.append(
                {
                    "paper_id": item["paper_id"],
                    "language": language,
                    "title": item["title"],
                    "source": "arXiv" if language == "en" else "КиберЛенинка",
                    "url": f"https://arxiv.org/abs/{item['paper_id']}"
                    if language == "en"
                    else f"https://cyberleninka.ru/article/n/{Path(item['pdf']).stem}/pdf",
                    "selection_reason": item.get(
                        "reason",
                        "Русскоязычная публикация по обработке текста/нейросетевым методам, включена для проверки мультиязычности и качества PDF-парсинга.",
                    ),
                }
            )
    if len(rows) != 30:
        raise RuntimeError(f"Expected 30 manual papers, got {len(rows)}")
    return rows


def write_markdown(benchmark: list[dict[str, Any]], manual: list[dict[str, Any]]) -> None:
    lines = [
        "# Обоснование выбора корпусов",
        "",
        "## Большой корпус локального тестирования: 120 статей",
        "",
        "В большой корпус включены 100 англоязычных публикаций arXiv и 20 русскоязычных публикаций КиберЛенинки. "
        "Англоязычная часть сформирована из статей по обработке естественного языка, большим языковым моделям, "
        "извлечению информации, рассуждению, оценке и безопасности, "
        "для которых были доступны PDF и результаты всех пяти локальных моделей в сфокусированной стратегии. "
        "Русскоязычная часть сформирована из доступных публикаций по обработке естественного языка, извлечению информации, "
        "классификации текстов и нейросетевым языковым моделям. Такой состав нужен для проверки локального конвейера на "
        "английском и русском языках, а также для выявления ошибок PDF-парсинга.",
        "",
        "Обоснование состава 120 публикаций: корпус не является случайной выборкой из всех arXiv/КиберЛенинки, а сформирован как "
        "прикладное экспериментальное сравнение для задачи извлечения научных проблем. В него включались статьи, которые одновременно удовлетворяют "
        "следующим условиям: наличие локального PDF, тематическая связь с обработкой естественного языка, большими языковыми моделями, "
        "извлечением информации или анализом текста, возможность автоматического парсинга конвейером SciExtract и наличие результатов "
        "всех пяти локальных моделей. Это обеспечивает сопоставимость всех 2400 локальных результатов: каждая статья оценивалась одной "
        "и той же сеткой 5 моделей x 4 стратегии. Машинная референсная проверка имеет отдельное покрытие, поскольку требует дополнительной "
        "разметки полного текста большой моделью.",
        "",
        "| N | ID | Язык | Название | Источник | URL |",
        "|---:|---|---|---|---|---|",
    ]
    for idx, item in enumerate(benchmark, 1):
        lines.append(
            f"| {idx} | {item['paper_id']} | {item['language']} | {item['title']} | {item['source']} | {item['url']} |"
        )

    lines.extend(
        [
            "",
            "## Ручная выборка: 30 статей",
            "",
            "Ручная выборка является стратифицированной подвыборкой большого корпуса: 20 англоязычных и 10 русскоязычных публикаций. "
            "Она отбиралась не случайно, а по пригодности для содержательной вычитки научной проблемы: наличие явной постановки проблемы, "
            "релевантность теме нейросетевых и языковых моделей, разнообразие задач и наличие русскоязычных PDF для проверки мультиязычности. "
            "Для каждой статьи вручную выделялась главная исследовательская проблема, затем с ней сравнивались машинная референсная разметка "
            "и результаты пяти локальных моделей в сфокусированной стратегии.",
            "",
            "Обоснование пропорции 20 + 10: англоязычная часть больше, поскольку основной корпус arXiv используется для сравнения "
            "моделей и стратегий на современных NLP/LLM-публикациях; русскоязычная часть выделена отдельно как контрольный языковой "
            "срез, достаточный для проверки качества парсинга КиберЛенинки, мультиязычной генерации и сопоставления формулировок. "
            "Такой объём ручной проверки сохраняет реализуемость полной вычитки, но покрывает оба языка, разные типы PDF-вёрстки "
            "и разные классы исследовательских проблем.",
            "",
            "| N | ID | Язык | Название | Причина включения | URL |",
            "|---:|---|---|---|---|---|",
        ]
    )
    for idx, item in enumerate(manual, 1):
        lines.append(
            f"| {idx} | {item['paper_id']} | {item['language']} | {item['title']} | {item['selection_reason']} | {item['url']} |"
        )

    OUT_RESEARCH.parent.mkdir(parents=True, exist_ok=True)
    OUT_RESEARCH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    english = build_english()
    russian = build_russian()
    benchmark = english + russian
    manual = build_manual()
    OUT_BENCHMARK.write_text(
        json.dumps(
            {
                "description": "Final local benchmark corpus: 100 arXiv EN papers + 20 CyberLeninka RU papers.",
                "selection_criteria": [
                    "PDF доступен локально и парсится пайплайном SciExtract.",
                    "Тематика связана с NLP, LLM, information extraction, reasoning, evaluation или анализом текста.",
                    "Для EN-корпуса статья присутствует в общих результатах всех пяти локальных моделей.",
                    "Для RU-корпуса статья взята из локального набора КиберЛенинки по NLP/нейросетевым методам.",
                    "Корпус фиксируется как единая выборка для локального экспериментального сравнения.",
                ],
                "english_count": len(english),
                "russian_count": len(russian),
                "total_count": len(benchmark),
                "papers": benchmark,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    write_markdown(benchmark, manual)
    print(f"benchmark={len(benchmark)} manual={len(manual)}")
    print(OUT_BENCHMARK)
    print(OUT_RESEARCH)


if __name__ == "__main__":
    main()
