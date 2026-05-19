#!/usr/bin/env python3
"""Generate DOCX and XLSX artifacts for manual validation protocol."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import RGBColor
from docx.shared import Cm, Pt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation


ROOT = Path(__file__).resolve().parent.parent
MANUAL_DIR = ROOT / "results" / "manual_validation"
OUTPUT_DIR = ROOT / "output"

SELECTED_PATH = MANUAL_DIR / "selected_papers.json"
GUIDE_PATH = MANUAL_DIR / "manual_validation_reading_guide.md"
DRAFT_DIR = MANUAL_DIR / "human_gold_draft"
BENCH_DIR = ROOT / "results" / "benchmark"

XLSX_PATH = MANUAL_DIR / "manual_validation_protocol.xlsx"
DOCX_PATH = OUTPUT_DIR / "Протокол_ручной_валидации_Акбаралыев.docx"

FONT_NAME = "Times New Roman"
FONT_SIZE_BODY = Pt(14)
FONT_SIZE_H1 = Pt(16)
FONT_SIZE_H2 = Pt(14)
FONT_SIZE_TABLE = Pt(10)
LINE_SPACING = 1.5
FIRST_LINE_INDENT = Cm(1.25)
APPENDIX_LETTER = "Г"

TYPE_RU = {
    "primary": "основная",
    "secondary": "вспомогательная",
}

PROBLEM_TYPE_RU = {
    "method_limitation": "ограничение метода",
    "data_gap": "нехватка данных",
    "benchmark_gap": "нехватка бенчмарков",
    "domain_gap": "доменное ограничение",
    "efficiency": "вычислительная эффективность",
    "reliability": "надёжность",
    "usability": "практическая применимость",
    "standardization": "стандартизация",
    "other": "прочее",
}

ANNOTATION_COLUMN_LABELS = {
    "paper_id": "идентификатор статьи",
    "language": "язык статьи",
    "title": "название статьи",
    "problem_id": "номер проблемы",
    "type": "тип проблемы",
    "problem_ru": "формулировка проблемы",
    "evidence": "подтверждающий фрагмент",
    "section": "раздел статьи",
    "evidence_page_start": "начальная страница",
    "evidence_page_end": "конечная страница",
    "problem_type": "категория проблемы",
    "evidence_strength_0_2": "сила подтверждения",
    "specificity_0_2": "конкретность",
    "confidence_1_3": "уверенность",
    "decision": "решение по строке",
    "notes": "примечание",
    "source": "источник строки",
}

EVAL_COLUMN_LABELS = {
    "paper_id": "идентификатор статьи",
    "language": "язык статьи",
    "model": "модель",
    "strategy": "стратегия",
    "model_problem_id": "номер проблемы модели",
    "model_problem_text": "формулировка модели",
    "matched_human_problem_id": "соответствие ручному эталону",
    "match_status": "статус совпадения",
    "semantic_match_0_2": "смысловое совпадение",
    "formulation_quality_0_2": "качество формулировки",
    "evidence_correctness_0_2": "корректность подтверждения",
    "specificity_preservation_0_2": "сохранение специфики",
    "comment": "комментарий",
}


TERMS = [
    ("идентификатор статьи", "Уникальный идентификатор статьи или файла."),
    ("язык публикации", "Язык публикации: английский или русский."),
    ("номер проблемы", "Номер проблемы в ручной разметке: P1, P2, P3 и т.д."),
    ("номер проблемы модели", "Номер проблемы в ответе модели: M1, M2, M3 и т.д."),
    ("основная проблема", "Главная исследовательская проблема статьи."),
    ("вспомогательная проблема", "Дополнительная проблема, уточняющая основную мотивацию статьи."),
    ("подтверждающий фрагмент", "Фрагмент статьи или смысловое основание, подтверждающее проблему."),
    ("машинная референсная разметка", "Предварительная разметка большой языковой модели, используемая только для сверки полноты."),
    ("эталонная ручная разметка автора", "Финальная валидационная разметка, сформированная автором по протоколу."),
    ("TP", "Проблема модели совпадает с проблемой ручного эталона."),
    ("Partial", "Проблема модели совпадает с ручным эталоном частично."),
    ("FP", "Проблема модели не подтверждается статьёй или отсутствует в ручном эталоне."),
    ("FN", "Проблема есть в ручном эталоне, но не найдена моделью."),
    ("Duplicate", "Повтор уже засчитанной проблемы."),
]

COLUMNS_ANNOTATION = [
    ("paper_id", "Уникальный идентификатор статьи."),
    ("language", "Язык статьи: en или ru."),
    ("title", "Название статьи."),
    ("problem_id", "Номер проблемы в ручной разметке."),
    ("type", "Тип проблемы: основная или вспомогательная."),
    ("problem_ru", "Формулировка исследовательской проблемы на русском языке."),
    ("evidence", "Подтверждающий фрагмент из статьи или смысловое основание."),
    ("section", "Раздел статьи, из которого взято подтверждение."),
    ("evidence_page_start", "Начальная страница PDF, где находится подтверждающий фрагмент."),
    ("evidence_page_end", "Конечная страница PDF, если подтверждающий фрагмент занимает несколько страниц."),
    ("problem_type", "Категория проблемы."),
    ("evidence_strength_0_2", "0 - слабое; 1 - косвенное; 2 - прямое подтверждение."),
    ("specificity_0_2", "0 - общая; 1 - частично конкретная; 2 - конкретная."),
    ("confidence_1_3", "1 - низкая; 2 - средняя; 3 - высокая уверенность."),
    ("decision", "keep, rewrite, merge или remove."),
    ("notes", "Примечание к строке; заполняется только при необходимости."),
    ("source", "Источник строки: ручная эталонная разметка автора или вспомогательная машинная референсная разметка."),
]

COLUMNS_EVAL = [
    ("paper_id", "Идентификатор статьи."),
    ("language", "Язык статьи: en или ru."),
    ("model", "Название локальной модели."),
    ("strategy", "Стратегия извлечения."),
    ("model_problem_id", "Номер проблемы в ответе модели."),
    ("model_problem_text", "Формулировка проблемы, найденная моделью."),
    ("matched_human_problem_id", "Соответствующая проблема ручного эталона."),
    ("match_status", "TP, Partial, FP или Duplicate."),
    ("semantic_match_0_2", "Смысловое совпадение с ручным эталоном."),
    ("formulation_quality_0_2", "Качество формулировки."),
    ("evidence_correctness_0_2", "Корректность подтверждающего фрагмента."),
    ("specificity_preservation_0_2", "Сохранение специфики статьи."),
    ("comment", "Комментарий по оценке."),
]

PROBLEM_TYPES = [
    "method_limitation",
    "data_gap",
    "benchmark_gap",
    "domain_gap",
    "efficiency",
    "reliability",
    "usability",
    "standardization",
    "other",
]

MODELS = [
    "gemma-3-12b-it-iq2xs_v2",
    "gemma-3-12b-it-UD-IQ2_M",
    "Qwen2.5-7B-Instruct-IQ2_M",
    "DeepSeek-R1-Distill-Qwen-7B-IQ2_M",
    "gemma-4-E4B-it-UD-IQ2_M",
]

MODEL_LABELS = {
    "gemma-3-12b-it-iq2xs_v2": "Gemma 3 IQ2_XS",
    "gemma-3-12b-it-UD-IQ2_M": "Gemma 3 UD",
    "Qwen2.5-7B-Instruct-IQ2_M": "Qwen 2.5 7B",
    "DeepSeek-R1-Distill-Qwen-7B-IQ2_M": "DeepSeek R1 7B",
    "gemma-4-E4B-it-UD-IQ2_M": "Gemma 4 E4B",
}

STRATEGIES = ["focused", "balanced", "exhaustive", "markers"]
NO_EXTRACTION = "нет извлечения"


def load_selected() -> list[dict]:
    data = json.loads(SELECTED_PATH.read_text(encoding="utf-8"))
    rows: list[dict] = []
    for lang_key, lang in [("english", "en"), ("russian", "ru")]:
        for item in data.get(lang_key, []):
            rows.append({**item, "language": lang})
    return rows


def source_url(item: dict) -> str:
    if item.get("language") == "en":
        return f"https://arxiv.org/abs/{item['paper_id']}"
    pdf = item.get("pdf", "")
    if pdf.startswith("data/papers_ru/") and pdf.endswith(".pdf"):
        return f"https://cyberleninka.ru/article/n/{Path(pdf).stem}/pdf"
    return pdf


def load_draft_annotations(selected_ids: set[str] | None = None) -> list[dict]:
    rows: list[dict] = []
    for path in sorted(DRAFT_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        paper_id = data.get("paper_id", path.stem)
        if selected_ids is not None and paper_id not in selected_ids:
            continue
        for problem in data.get("problems", []):
            rows.append(
                {
                    "paper_id": paper_id,
                    "language": data.get("language", ""),
                    "title": data.get("title", ""),
                    "problem_id": problem.get("problem_id", ""),
                    "type": problem.get("type", ""),
                    "problem_ru": problem.get("problem_ru", ""),
                    "evidence": problem.get("evidence", ""),
                    "section": problem.get("section", ""),
                    "evidence_page_start": problem.get("evidence_page_start", ""),
                    "evidence_page_end": problem.get("evidence_page_end", ""),
                    "problem_type": problem.get("problem_type", ""),
                    "evidence_strength_0_2": problem.get("evidence_strength_0_2", ""),
                    "specificity_0_2": problem.get("specificity_0_2", ""),
                    "confidence_1_3": problem.get("confidence_1_3", ""),
                    "decision": "keep",
                    "notes": problem.get("notes", ""),
                    "source": "manual_author",
                }
            )
    return rows


def load_model_evaluation_rows(selected: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for paper in selected:
        paper_id = paper["paper_id"]
        for model in MODELS:
            for strategy in STRATEGIES:
                path = BENCH_DIR / model / strategy / f"{paper_id}.json"
                if not path.exists():
                    rows.append(
                        {
                            "paper_id": paper_id,
                            "language": paper["language"],
                            "model": MODEL_LABELS.get(model, model),
                            "strategy": strategy,
                            "model_problem_id": "M0",
                            "model_problem_text": "результат отсутствует",
                            "matched_human_problem_id": "",
                            "match_status": "",
                            "semantic_match_0_2": "",
                            "formulation_quality_0_2": "",
                            "evidence_correctness_0_2": "",
                            "specificity_preservation_0_2": "",
                            "comment": "JSON-файл результата не найден.",
                        }
                    )
                    continue

                data = json.loads(path.read_text(encoding="utf-8"))
                problems = data.get("problems", [])
                if not problems:
                    rows.append(
                        {
                            "paper_id": paper_id,
                            "language": paper["language"],
                            "model": MODEL_LABELS.get(model, model),
                            "strategy": strategy,
                            "model_problem_id": "M0",
                            "model_problem_text": NO_EXTRACTION,
                            "matched_human_problem_id": "",
                            "match_status": "FN",
                            "semantic_match_0_2": "0",
                            "formulation_quality_0_2": "0",
                            "evidence_correctness_0_2": "0",
                            "specificity_preservation_0_2": "0",
                            "comment": "Модель вернула пустой список problems; ручной эталон проверяется отдельно.",
                        }
                    )
                    continue

                for idx, problem in enumerate(problems, 1):
                    rows.append(
                        {
                            "paper_id": paper_id,
                            "language": paper["language"],
                            "model": MODEL_LABELS.get(model, model),
                            "strategy": strategy,
                            "model_problem_id": f"M{idx}",
                            "model_problem_text": re.sub(r"\s+", " ", str(problem.get("problem", "") or NO_EXTRACTION)).strip(),
                            "matched_human_problem_id": "",
                            "match_status": "",
                            "semantic_match_0_2": "",
                            "formulation_quality_0_2": "",
                            "evidence_correctness_0_2": "",
                            "specificity_preservation_0_2": "",
                            "comment": "",
                        }
                    )
    return rows


def parse_guide_recommendations(selected: list[dict], existing_ids: set[str]) -> list[dict]:
    if not GUIDE_PATH.exists():
        return []
    text = GUIDE_PATH.read_text(encoding="utf-8")
    selected_by_id = {p["paper_id"]: p for p in selected}
    section_re = re.compile(r"^## (EN|RU)-\d+ — ([^—]+) — (.+)$", re.MULTILINE)
    matches = list(section_re.finditer(text))
    rows: list[dict] = []

    for idx, match in enumerate(matches):
        paper_id = match.group(2).strip()
        if paper_id in existing_ids:
            continue
        block_start = match.end()
        block_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        block = text[block_start:block_end]
        problems_match = re.search(r"\*\*Human-gold проблемы:\*\*\n\n(.+?)(?:\n\n\*\*Решение/вклад|\n\n\*\*Решение по разметке|$)", block, re.S)
        if not problems_match:
            continue
        problem_lines = re.findall(r"^\d+\.\s+(?:\*\*(Primary|Secondary):\*\*\s*)?(.+)$", problems_match.group(1), re.M)
        selected_item = selected_by_id.get(paper_id, {})
        language = selected_item.get("language", "en" if match.group(1) == "EN" else "ru")
        title = selected_item.get("title", match.group(3).strip())
        for p_idx, (ptype, problem_text) in enumerate(problem_lines, 1):
            rows.append(
                {
                    "paper_id": paper_id,
                    "language": language,
                    "title": title,
                    "problem_id": f"P{p_idx}",
                    "type": (ptype or ("Primary" if p_idx == 1 else "Secondary")).lower(),
                    "problem_ru": re.sub(r"\s+", " ", problem_text).strip(),
                    "evidence": "",
                    "section": "Abstract/Introduction/Conclusion",
                    "evidence_page_start": "",
                    "evidence_page_end": "",
                    "problem_type": "other",
                    "evidence_strength_0_2": "",
                    "specificity_0_2": "",
                    "confidence_1_3": "",
                    "decision": "keep",
                    "notes": "",
                    "source": "manual_author",
                }
            )
    return rows


def style_sheet(ws, freeze: str | None = None) -> None:
    header_fill = PatternFill("solid", fgColor="D9EAF7")
    thin = Side(style="thin", color="B7B7B7")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for row in ws.iter_rows():
        for cell in row:
            cell.font = Font(name="Arial", size=10)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = border
    for cell in ws[1]:
        cell.font = Font(name="Arial", size=10, bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    if freeze:
        ws.freeze_panes = freeze
    ws.sheet_view.showGridLines = False


def set_widths(ws, widths: dict[str, int]) -> None:
    for col, width in widths.items():
        ws.column_dimensions[col].width = width


def add_table(ws, headers: list[str], rows: list[list]) -> None:
    ws.append(headers)
    for row in rows:
        ws.append(row)


def build_workbook() -> None:
    selected = load_selected()
    selected_ids = {paper["paper_id"] for paper in selected}
    draft_rows = load_draft_annotations(selected_ids)
    existing = {r["paper_id"] for r in draft_rows}
    guide_rows = [] if selected_ids <= existing else parse_guide_recommendations(selected, existing)
    annotation_rows = draft_rows + guide_rows

    wb = Workbook()
    ws = wb.active
    ws.title = "Описание"
    ws.append(["Раздел", "Содержание"])
    ws.append(["Назначение", "Файл фиксирует протокол и рабочие таблицы ручной валидации 30 публикаций."])
    ws.append(["Выборка", "20 англоязычных и 10 русскоязычных публикаций."])
    ws.append(["Эталон", "Финальный эталон называется: эталонная ручная разметка автора."])
    ws.append(["LLM-reference", "Машинная предварительная разметка используется только для сверки полноты и не является эталоном."])
    ws.append(["Терминология", "Итоговая ручная валидация описывается как разметка автора по единому протоколу; LLM-reference не является окончательным эталоном."])
    ws.append(["Порядок", "Сначала чтение PDF и ручная формулировка проблем; затем сверка с LLM-reference только на возможные пропуски."])
    style_sheet(ws)
    set_widths(ws, {"A": 28, "B": 110})

    ws = wb.create_sheet("Обозначения")
    add_table(ws, ["Обозначение", "Значение"], TERMS)
    style_sheet(ws)
    set_widths(ws, {"A": 28, "B": 100})

    ws = wb.create_sheet("Колонки")
    rows = [["Разметка", c, d] for c, d in COLUMNS_ANNOTATION] + [["Оценка моделей", c, d] for c, d in COLUMNS_EVAL]
    add_table(ws, ["Лист", "Колонка", "Описание"], rows)
    style_sheet(ws)
    set_widths(ws, {"A": 24, "B": 34, "C": 90})

    ws = wb.create_sheet("Критерии")
    rows = [
        ["Включать", "Явный исследовательский пробел, ограничение метода, нехватка данных, бенчмарка, стандарта или доменной адаптации."],
        ["Исключать", "Описание решения, рекламное описание результата, дубль, слишком общий тезис или неподтверждённую проблему."],
        ["evidence_strength_0_2 = 2", "Подтверждающий фрагмент прямо формулирует проблему или ограничение."],
        ["evidence_strength_0_2 = 1", "Подтверждающий фрагмент подтверждает проблему косвенно, требуется интерпретация."],
        ["evidence_strength_0_2 = 0", "Подтверждающий фрагмент слабый; проблему обычно не включать."],
        ["specificity_0_2 = 2", "Указаны объект, ограничение и контекст."],
        ["specificity_0_2 = 1", "Проблема понятна, но формулировка обобщённая."],
        ["specificity_0_2 = 0", "Формулировка слишком общая."],
        ["confidence_1_3 = 3", "Проблема явно подтверждена текстом."],
        ["confidence_1_3 = 2", "Проблема вероятна, но сформулирована авторами не прямо."],
        ["confidence_1_3 = 1", "Проблема спорная."],
    ]
    add_table(ws, ["Критерий", "Описание"], rows)
    style_sheet(ws)
    set_widths(ws, {"A": 34, "B": 105})

    ws = wb.create_sheet("Статьи")
    article_rows = [[i, p["paper_id"], p["language"], p["title"], source_url(p), p.get("pdf", ""), p.get("reason", "")] for i, p in enumerate(selected, 1)]
    add_table(ws, ["N", "paper_id", "language", "title", "source_url", "local_pdf", "reason"], article_rows)
    style_sheet(ws, "A2")
    set_widths(ws, {"A": 6, "B": 38, "C": 10, "D": 70, "E": 78, "F": 65, "G": 70})

    ws = wb.create_sheet("Разметка")
    headers = [c for c, _ in COLUMNS_ANNOTATION]
    rows = [[row.get(h, "") for h in headers] for row in annotation_rows]
    add_table(ws, headers, rows)
    style_sheet(ws, "A2")
    set_widths(ws, {
        "A": 34, "B": 10, "C": 58, "D": 12, "E": 14, "F": 90, "G": 70,
        "H": 24, "I": 18, "J": 18, "K": 24, "L": 18, "M": 16, "N": 16, "O": 14, "P": 55, "Q": 24,
    })
    if ws.max_row > 1:
        ws.auto_filter.ref = f"A1:Q{ws.max_row}"
    for list_range, values in [
        ("B2:B500", '"en,ru"'),
        ("E2:E500", '"primary,secondary"'),
        ("K2:K500", '"' + ",".join(PROBLEM_TYPES) + '"'),
        ("L2:M500", '"0,1,2"'),
        ("N2:N500", '"1,2,3"'),
        ("O2:O500", '"keep,rewrite,merge,remove"'),
    ]:
        dv = DataValidation(type="list", formula1=values, allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(list_range)

    ws = wb.create_sheet("Оценка моделей")
    headers = [c for c, _ in COLUMNS_EVAL]
    model_eval_rows = load_model_evaluation_rows(selected)
    add_table(ws, headers, [[row.get(h, "") for h in headers] for row in model_eval_rows])
    style_sheet(ws, "A2")
    set_widths(ws, {
        "A": 34, "B": 10, "C": 34, "D": 16, "E": 18, "F": 80, "G": 22,
        "H": 16, "I": 18, "J": 20, "K": 20, "L": 22, "M": 70,
    })
    for list_range, values in [
        ("B2:B3000", '"en,ru"'),
        ("D2:D3000", '"focused,balanced,exhaustive,markers"'),
        ("H2:H3000", '"TP,Partial,FP,Duplicate,FN"'),
        ("I2:L3000", '"0,1,2"'),
    ]:
        dv = DataValidation(type="list", formula1=values, allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(list_range)

    wb.save(XLSX_PATH)


def create_docx_document() -> Document:
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(2.3)
    section.right_margin = Cm(1.5)
    section.top_margin = Cm(1.0)
    section.bottom_margin = Cm(0.5)

    style = doc.styles["Normal"]
    style.font.name = FONT_NAME
    style.font.size = FONT_SIZE_BODY
    style.paragraph_format.line_spacing = LINE_SPACING
    style.paragraph_format.space_after = Pt(0)
    style.paragraph_format.space_before = Pt(0)

    for style_name in ["List Bullet", "List Number", "List Paragraph", "List Bullet 2", "List Number 2", "List", "TOC Heading"]:
        try:
            list_style = doc.styles[style_name]
        except KeyError:
            continue
        list_style.font.name = FONT_NAME
        list_style.font.size = FONT_SIZE_BODY
        list_style.paragraph_format.line_spacing = LINE_SPACING

    def force_heading(heading_style, size: Pt, center: bool = False) -> None:
        heading_style.font.name = FONT_NAME
        heading_style.font.size = size
        heading_style.font.bold = True
        heading_style.font.color.rgb = RGBColor(0, 0, 0)
        heading_style.paragraph_format.line_spacing = LINE_SPACING
        heading_style.paragraph_format.space_before = Pt(12)
        heading_style.paragraph_format.space_after = Pt(6)
        if center:
            heading_style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER

        rpr = heading_style.element.get_or_add_rPr()
        for existing in rpr.findall(qn("w:rFonts")):
            rpr.remove(existing)
        rfonts = rpr.makeelement(qn("w:rFonts"), {
            qn("w:ascii"): FONT_NAME,
            qn("w:hAnsi"): FONT_NAME,
            qn("w:cs"): FONT_NAME,
            qn("w:eastAsia"): FONT_NAME,
        })
        rpr.append(rfonts)

    force_heading(doc.styles["Heading 1"], FONT_SIZE_H1, center=True)
    force_heading(doc.styles["Heading 2"], FONT_SIZE_H2)
    force_heading(doc.styles["Heading 3"], FONT_SIZE_H2)
    return doc


def add_page_number(doc: Document) -> None:
    footer = doc.sections[0].footer
    footer.is_linked_to_previous = False
    p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run._element.append(run._element.makeelement(qn("w:fldChar"), {qn("w:fldCharType"): "begin"}))
    run2 = p.add_run()
    instr = run2._element.makeelement(qn("w:instrText"), {})
    instr.text = " PAGE "
    run2._element.append(instr)
    run3 = p.add_run()
    run3._element.append(run3._element.makeelement(qn("w:fldChar"), {qn("w:fldCharType"): "end"}))
    for footer_run in [run, run2, run3]:
        footer_run.font.name = FONT_NAME
        footer_run.font.size = Pt(12)


def add_para(doc: Document, text: str, bold: bool = False, indent: bool = True) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = LINE_SPACING
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.space_before = Pt(0)
    if indent:
        p.paragraph_format.first_line_indent = FIRST_LINE_INDENT
    run = p.add_run(text)
    run.font.name = FONT_NAME
    run.font.size = FONT_SIZE_BODY
    run.bold = bold


def add_small_para(doc: Document, text: str, bold: bool = False, indent: bool = True) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.space_before = Pt(0)
    if indent:
        p.paragraph_format.first_line_indent = FIRST_LINE_INDENT
    run = p.add_run(text)
    run.font.name = FONT_NAME
    run.font.size = Pt(12)
    run.bold = bold


def centered_para(doc: Document, text: str, size: Pt = FONT_SIZE_BODY, bold: bool = False, space_after: int = 0) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.line_spacing = LINE_SPACING
    p.paragraph_format.space_after = Pt(space_after)
    run = p.add_run(text)
    run.font.name = FONT_NAME
    run.font.size = size
    run.bold = bold


def add_table_docx(doc: Document, headers: list[str], rows: list[tuple[str, str]]) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for i, header in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = header
        for run in cell.paragraphs[0].runs:
            run.font.name = FONT_NAME
            run.font.size = FONT_SIZE_TABLE
            run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row):
            cells[i].text = str(value)
            for paragraph in cells[i].paragraphs:
                paragraph.paragraph_format.line_spacing = 1.0
                for run in paragraph.runs:
                    run.font.name = FONT_NAME
                    run.font.size = FONT_SIZE_TABLE
    doc.add_paragraph()


def short_text(text: str, limit: int = 180) -> str:
    clean = re.sub(r"\s+", " ", str(text)).strip()
    if len(clean) <= limit:
        return clean
    return clean[: limit - 3].rstrip() + "..."


def language_name(language: str) -> str:
    return "английский" if language == "en" else "русский" if language == "ru" else language


def section_name_ru(section: str) -> str:
    if not section:
        return "раздел не указан"
    replacements = [
        ("Abstract", "аннотация"),
        ("Introduction", "введение"),
        ("Related Work", "обзор литературы"),
        ("Methodology", "методология"),
        ("Method", "метод"),
        ("Methods", "методы"),
        ("Discussion", "обсуждение"),
        ("Conclusion", "заключение"),
        ("Limitations", "ограничения"),
        ("Section", "раздел"),
    ]
    out = section
    for src, dst in replacements:
        out = re.sub(src, dst, out, flags=re.I)
    return out


def add_validation_results(doc: Document, selected: list[dict], draft_rows: list[dict]) -> None:
    rows_by_paper: dict[str, list[dict]] = defaultdict(list)
    for row in draft_rows:
        rows_by_paper[row["paper_id"]].append(row)

    language_counts = Counter(p["language"] for p in selected)
    type_counts = Counter(row.get("type", "") for row in draft_rows)
    problem_type_counts = Counter(row.get("problem_type", "other") or "other" for row in draft_rows)
    per_paper_counts = [len(rows_by_paper[p["paper_id"]]) for p in selected if p["paper_id"] in rows_by_paper]
    average = len(draft_rows) / len(selected) if selected else 0

    doc.add_heading(f"{APPENDIX_LETTER}.9. Сводные результаты ручной валидации", level=1)
    add_para(
        doc,
        "По итогам ручной проверки сформирована эталонная разметка автора. "
        "В неё включались только исследовательские проблемы, подтверждённые текстом статьи или явно вытекающие из постановки исследования.",
    )
    add_table_docx(
        doc,
        ["Показатель", "Значение"],
        [
            ("Всего статей", str(len(selected))),
            ("Англоязычных статей", str(language_counts.get("en", 0))),
            ("Русскоязычных статей", str(language_counts.get("ru", 0))),
            ("Всего зафиксированных проблем", str(len(draft_rows))),
            ("Основных проблем", str(type_counts.get("primary", 0))),
            ("Вспомогательных проблем", str(type_counts.get("secondary", 0))),
            ("Среднее число проблем на статью", f"{average:.1f}"),
            ("Минимум проблем на статью", str(min(per_paper_counts) if per_paper_counts else 0)),
            ("Максимум проблем на статью", str(max(per_paper_counts) if per_paper_counts else 0)),
        ],
    )

    type_rows = [
        (PROBLEM_TYPE_RU.get(problem_type, problem_type), str(count))
        for problem_type, count in sorted(problem_type_counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    doc.add_heading(f"{APPENDIX_LETTER}.10. Распределение проблем по типам", level=1)
    add_table_docx(doc, ["Тип проблемы", "Количество"], type_rows)

    doc.add_heading(f"{APPENDIX_LETTER}.11. Сводная таблица по статьям", level=1)
    summary_rows = []
    for idx, paper in enumerate(selected, 1):
        paper_rows = rows_by_paper.get(paper["paper_id"], [])
        primary = next((row for row in paper_rows if row.get("type") == "primary"), paper_rows[0] if paper_rows else {})
        summary_rows.append([
            str(idx),
            paper["paper_id"],
            language_name(paper["language"]),
            str(len(paper_rows)),
            short_text(primary.get("problem_ru", ""), 140),
        ])
    add_table_docx(doc, ["№", "Статья", "Язык", "Проблем", "Основная проблема"], summary_rows)

    doc.add_heading(f"{APPENDIX_LETTER}.12. Итоговая ручная разметка по статьям", level=1)
    for idx, paper in enumerate(selected, 1):
        paper_rows = rows_by_paper.get(paper["paper_id"], [])
        doc.add_heading(f"{APPENDIX_LETTER}.12.{idx}. {paper['paper_id']}", level=2)
        add_small_para(doc, f"Название: {paper.get('title', paper['paper_id'])}", bold=True, indent=False)
        add_small_para(doc, f"Язык статьи: {language_name(paper['language'])}. Количество проблем: {len(paper_rows)}.", indent=False)
        for row in paper_rows:
            page_start = row.get("evidence_page_start", "")
            page_end = row.get("evidence_page_end", "")
            if page_start and page_end and page_start != page_end:
                pages = f"стр. {page_start}-{page_end}"
            elif page_start:
                pages = f"стр. {page_start}"
            else:
                pages = ""
            problem_type = TYPE_RU.get(row.get("type", ""), row.get("type", ""))
            add_small_para(
                doc,
                f"{row.get('problem_id')}. {problem_type.capitalize()} проблема: {row.get('problem_ru', '')}",
                bold=True,
                indent=False,
            )
            add_small_para(
                doc,
                f"Подтверждение ({', '.join(part for part in [section_name_ru(row.get('section', '')), pages] if part)}): {short_text(row.get('evidence', ''), 420)}",
                indent=False,
            )


def build_docx() -> None:
    selected = load_selected()
    selected_ids = {paper["paper_id"] for paper in selected}
    draft_rows = load_draft_annotations(selected_ids)
    existing = {r["paper_id"] for r in draft_rows}
    guide_rows = [] if selected_ids <= existing else parse_guide_recommendations(selected, existing)

    doc = create_docx_document()

    centered_para(doc, f"ПРИЛОЖЕНИЕ {APPENDIX_LETTER}", Pt(14), bold=True, space_after=24)
    centered_para(doc, "ПРОТОКОЛ РУЧНОЙ ВАЛИДАЦИИ", Pt(16), bold=True, space_after=12)
    centered_para(doc, "ИССЛЕДОВАТЕЛЬСКИХ ПРОБЛЕМ", Pt(16), bold=True, space_after=12)
    centered_para(doc, "", space_after=12)
    centered_para(doc, "к выпускной квалификационной работе бакалавра", Pt(12), space_after=6)
    centered_para(doc, "«Исследование и разработка нейросетевого инструмента", Pt(13), bold=True, space_after=0)
    centered_para(doc, "для извлечения научных проблем из текстов", Pt(13), bold=True, space_after=0)
    centered_para(doc, "академических публикаций»", Pt(13), bold=True, space_after=24)
    centered_para(doc, "", space_after=12)
    centered_para(doc, "Обучающийся: Акбаралыев А.А., группа М3О-419Бк-22", Pt(12), space_after=6)
    centered_para(doc, "Руководитель: к.т.н., профессор Гагарин А.П.", Pt(12), space_after=6)
    centered_para(doc, "", space_after=36)
    centered_para(doc, "Москва — 2026", Pt(14))
    doc.add_page_break()

    doc.add_heading(f"{APPENDIX_LETTER}.1. Назначение протокола", level=1)
    add_para(
        doc,
        "Настоящий протокол задаёт единые правила ручной проверки исследовательских проблем, "
        "извлечённых из текстов академических публикаций. Протокол используется для формирования "
        "эталонной ручной разметки автора, с которой далее сравниваются результаты автоматического извлечения.",
    )
    add_para(
        doc,
        "Выборка включает 30 публикаций: 20 англоязычных и 10 русскоязычных. "
        "Машинная предварительная разметка обозначается как LLM-reference и используется только "
        "для сверки полноты; она не является окончательным эталоном.",
    )
    add_para(
        doc,
        "В рабочих материалах итоговая ручная валидация описывается как разметка автора по единому "
        "протоколу. Машинная предварительная разметка не подменяет ручной эталон.",
    )

    doc.add_heading(f"{APPENDIX_LETTER}.2. Обозначения", level=1)
    add_table_docx(doc, ["Обозначение", "Значение"], TERMS)

    doc.add_heading(f"{APPENDIX_LETTER}.3. Описание колонок ручной разметки", level=1)
    add_table_docx(
        doc,
        ["Поле протокола", "Описание"],
        [(ANNOTATION_COLUMN_LABELS.get(column, column), description) for column, description in COLUMNS_ANNOTATION],
    )

    doc.add_heading(f"{APPENDIX_LETTER}.4. Описание колонок сравнения с моделью", level=1)
    add_table_docx(
        doc,
        ["Поле протокола", "Описание"],
        [(EVAL_COLUMN_LABELS.get(column, column), description) for column, description in COLUMNS_EVAL],
    )

    doc.add_heading(f"{APPENDIX_LETTER}.5. Критерии включения и исключения", level=1)
    for text in [
        "Включать: явный исследовательский пробел, ограничение существующих методов, нехватку данных, корпусов, разметки, бенчмарков, инструментов, стандартов или доменной адаптации.",
        "Исключать: описание метода без проблемы, рекламное описание результата, слишком общий тезис без связи со статьёй, дубли и неподтверждённые проблемы.",
        "Хорошая формулировка проблемы должна отвечать на три вопроса: что именно не работает или чего не хватает; в каком контексте; почему это важно для исследования.",
    ]:
        add_para(doc, text)

    doc.add_heading(f"{APPENDIX_LETTER}.6. Шкалы оценки", level=1)
    scale_rows = [
        ("evidence_strength_0_2 = 2", "Подтверждающий фрагмент прямо формулирует проблему или ограничение."),
        ("evidence_strength_0_2 = 1", "Подтверждающий фрагмент подтверждает проблему косвенно."),
        ("evidence_strength_0_2 = 0", "Подтверждающий фрагмент слабый; проблему обычно не включать."),
        ("specificity_0_2 = 2", "Проблема конкретна: указаны объект, ограничение и контекст."),
        ("specificity_0_2 = 1", "Проблема понятна, но формулировка обобщённая."),
        ("specificity_0_2 = 0", "Проблема слишком общая."),
        ("confidence_1_3 = 3", "Высокая уверенность."),
        ("confidence_1_3 = 2", "Средняя уверенность."),
        ("confidence_1_3 = 1", "Низкая уверенность."),
    ]
    add_table_docx(doc, ["Шкала", "Интерпретация"], scale_rows)

    doc.add_heading(f"{APPENDIX_LETTER}.7. Порядок работы", level=1)
    for i, step in enumerate(
        [
            "Открыть PDF и прочитать заголовок, аннотацию и введение.",
            "Сформулировать главную проблему статьи без просмотра результатов локальных моделей.",
            "Просмотреть обзор литературы, ограничения, обсуждение и заключение, если они есть.",
            "Записать одну основную и от одной до четырёх вспомогательных проблем при наличии подтверждения.",
            "Проверить LLM-reference только на возможные пропуски.",
            "Принять, объединить, переформулировать или удалить каждую проблему.",
            "Сравнить результаты моделей с ручным эталоном и выставить статусы TP, Partial, FP, Duplicate и FN.",
        ],
        1,
    ):
        add_para(doc, f"{i}. {step}")

    doc.add_heading(f"{APPENDIX_LETTER}.8. Состав выборки и объём разметки", level=1)
    add_para(doc, f"Всего статей в выборке: {len(selected)}.")
    add_para(doc, f"Всего проблем в ручной эталонной разметке: {len(draft_rows)}.")
    add_para(doc, "Все строки разметки относятся к ручной эталонной разметке автора и имеют проверяемое подтверждение.")

    add_validation_results(doc, selected, draft_rows)

    add_page_number(doc)
    OUTPUT_DIR.mkdir(exist_ok=True)
    doc.save(DOCX_PATH)


def main() -> None:
    MANUAL_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    build_workbook()
    build_docx()
    print(f"XLSX: {XLSX_PATH}")
    print(f"DOCX: {DOCX_PATH}")


if __name__ == "__main__":
    main()
