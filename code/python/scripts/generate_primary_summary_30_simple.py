#!/usr/bin/env python3
"""Generate one-row-per-paper primary-problem comparison for 30 papers."""

from __future__ import annotations

import json
import re
import ast
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side


ROOT = Path(__file__).resolve().parent.parent
MANUAL_DIR = ROOT / "results" / "manual_validation"
BENCH_DIR = ROOT / "results" / "benchmark"
EXPERT_GOLD_DIR = ROOT / "results" / "expert" / "gold"

SELECTED_PATH = MANUAL_DIR / "selected_papers.json"
DRAFT_DIR = MANUAL_DIR / "human_gold_draft"
OUT_XLSX = MANUAL_DIR / "primary_summary_30_simple.xlsx"
OUT_MD = MANUAL_DIR / "primary_summary_30_simple.md"
NO_EXTRACTION = "нет извлечения"
NO_LLM_REFERENCE = "не сформирован (статья добавлена в ручную выборку после основного LLM-reference прогона)"

MODELS = [
    ("gemma-3-12b-it-UD-IQ2_M", "Gemma 3 UD"),
]


def short(text: str, limit: int = 360) -> str:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(clean) <= limit:
        return clean
    return clean[: limit - 3].rstrip() + "..."


def clean_problem_text(value: object) -> str:
    if isinstance(value, dict):
        return clean_problem_text(value.get("problem") or value.get("problem_ru") or "")
    text = str(value or "").strip()
    if text.startswith("{") and "'problem'" in text:
        try:
            parsed = ast.literal_eval(text)
            if isinstance(parsed, dict):
                return clean_problem_text(parsed.get("problem", text))
        except Exception:
            pass
    return text


def load_selected() -> list[dict]:
    data = json.loads(SELECTED_PATH.read_text(encoding="utf-8"))
    rows: list[dict] = []
    for key, lang in [("english", "en"), ("russian", "ru")]:
        for item in data.get(key, []):
            rows.append({**item, "language": lang})
    return rows


def paper_url(item: dict) -> str:
    if item["language"] == "en":
        return f"https://arxiv.org/abs/{item['paper_id']}"
    pdf = item.get("pdf", "")
    if pdf.startswith("data/papers_ru/") and pdf.endswith(".pdf"):
        return f"https://cyberleninka.ru/article/n/{Path(pdf).stem}/pdf"
    return pdf


def first_primary(problems: list[dict], text_key: str) -> str:
    if not problems:
        return ""
    primary = next((p for p in problems if p.get("type") == "primary"), problems[0])
    return clean_problem_text(primary.get(text_key) or primary.get("problem") or primary.get("problem_ru") or "")


def manual_primary(paper_id: str) -> str:
    path = DRAFT_DIR / f"{paper_id}.json"
    if not path.exists():
        return ""
    data = json.loads(path.read_text(encoding="utf-8"))
    return first_primary(data.get("problems", []), "problem_ru")


def llm_reference_primary(paper_id: str) -> str:
    path = EXPERT_GOLD_DIR / f"{paper_id}.json"
    if not path.exists():
        return NO_LLM_REFERENCE
    data = json.loads(path.read_text(encoding="utf-8"))
    return first_primary(data.get("problems", []), "problem") or NO_LLM_REFERENCE


def local_primary(model: str, paper_id: str) -> str:
    path = BENCH_DIR / model / "focused" / f"{paper_id}.json"
    if not path.exists():
        return ""
    data = json.loads(path.read_text(encoding="utf-8"))
    text = first_primary(data.get("problems", []), "problem")
    return text or NO_EXTRACTION


def style_sheet(ws) -> None:
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    header_fill = PatternFill("solid", fgColor="D9EAF7")
    thin = Side(style="thin", color="B7B7B7")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for row in ws.iter_rows():
        for cell in row:
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.font = Font(name="Times New Roman", size=11)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = Font(name="Times New Roman", size=11, bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def main() -> None:
    rows = []
    for idx, item in enumerate(load_selected(), 1):
        paper_id = item["paper_id"]
        rows.append([
            idx,
            item["title"],
            paper_url(item),
            item["language"],
            paper_id,
            *[short(local_primary(model, paper_id)) for model, _ in MODELS],
            short(llm_reference_primary(paper_id)),
            short(manual_primary(paper_id)),
            "",
            "",
        ])

    headers = [
        "N",
        "Title",
        "URL/PDF",
        "Lang",
        "paper_id",
        *[label for _, label in MODELS],
        "Большая LLM-reference",
        "Ручная вычитка Primary",
        "Коэф. соответствия",
        "Итог/комментарий",
    ]

    wb = Workbook()
    ws = wb.active
    ws.title = "Сводка 30"
    ws.append(headers)
    for row in rows:
        ws.append(row)
    style_sheet(ws)

    widths = {
        "A": 5,
        "B": 42,
        "C": 58,
        "D": 8,
        "E": 28,
        "F": 50,
        "G": 55,
        "H": 55,
        "I": 16,
        "J": 36,
    }
    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    ws = wb.create_sheet("Описание")
    ws.append(["Поле", "Описание"])
    ws.append(["Одна строка", "Одна статья из ручной выборки 30 публикаций."])
    ws.append(["Локальные модели", "Показан focused-результат, то есть главная проблема, извлечённая локальной моделью."])
    ws.append(["Большая LLM-reference", "Главная проблема из машинной референсной разметки полного текста."])
    ws.append(["Ручная вычитка Primary", "Главная проблема, оставленная после ручной вычитки."])
    ws.append(["Коэф. соответствия", "Пустая колонка для ручного заполнения после просмотра строки."])
    style_sheet(ws)
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 100

    MANUAL_DIR.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_XLSX)

    md_lines = [
        "# Сводка 30 статей: главная проблема",
        "",
        "| N | Title | Gemma 3 UD | Большая LLM-reference | Ручная вычитка Primary | Коэф. |",
        "|---:|---|---|---|---|---|",
    ]
    for row in rows:
        md_lines.append(
            f"| {row[0]} | {short(row[1], 70)} | {short(row[5], 100)} | {short(row[6], 100)} | {short(row[7], 100)} |  |"
        )
    OUT_MD.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(f"XLSX: {OUT_XLSX}")
    print(f"MD: {OUT_MD}")
    print(f"rows={len(rows)}")


if __name__ == "__main__":
    main()
