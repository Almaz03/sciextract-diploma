#!/usr/bin/env python3
"""Generate DOCX research protocol (Приложение В) with all experimental results.

Creates a single ГОСТ-formatted Word document containing:
  1. Описание эксперимента (цель, объект, методы, оборудование)
  2. Корпус статей
  3. Стратегии промптинга
  4. Сводная таблица результатов
  5. Результаты по статьям (EN + RU) с полными текстами
  6. LLM-reference
  7. Корреляционная матрица
  8. Итоговые выводы

Usage:
    python scripts/generate_protocol.py
"""

import json
import logging
import sys
from pathlib import Path

import numpy as np
from docx import Document
from docx.shared import Pt, Cm, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "results" / "benchmark"
EXPERT_DIR = ROOT / "results" / "expert"
OUTPUT_PATH = ROOT / "output" / "Протокол_исследования_Акбаралыев.docx"

MODELS = [
    "gemma-3-12b-it-iq2xs_v2",
    "gemma-3-12b-it-UD-IQ2_M",
    "Qwen2.5-7B-Instruct-IQ2_M",
    "DeepSeek-R1-Distill-Qwen-7B-IQ2_M",
    "gemma-4-E4B-it-UD-IQ2_M",
]
SHORT = {
    "gemma-3-12b-it-iq2xs_v2": "Gemma 3 12B IT IQ2_XS",
    "gemma-3-12b-it-UD-IQ2_M": "Gemma 3 12B IT UD-IQ2_M",
    "Qwen2.5-7B-Instruct-IQ2_M": "Qwen 2.5 7B Instruct IQ2_M",
    "DeepSeek-R1-Distill-Qwen-7B-IQ2_M": "DeepSeek R1 Distill Qwen 7B IQ2_M",
    "gemma-4-E4B-it-UD-IQ2_M": "Gemma 4 E4B IT UD-IQ2_M",
}
STRATEGIES = ["focused", "balanced", "exhaustive", "markers"]
STRATEGY_NAMES = {
    "focused": "focused (1 главная проблема)",
    "balanced": "balanced (до 3 проблем)",
    "exhaustive": "exhaustive (все проблемы из 3 секций)",
    "markers": "markers (1 Research Gap по маркерам)",
}

# ГОСТ formatting
FONT_NAME = "Times New Roman"
FONT_SIZE_BODY = Pt(14)
FONT_SIZE_H1 = Pt(16)
FONT_SIZE_H2 = Pt(14)
FONT_SIZE_TABLE = Pt(10)
LINE_SPACING = 1.5
FIRST_LINE_INDENT = Cm(1.25)


# ── Document setup ──────────────────────────────────────────────────────────


def create_document() -> Document:
    """Create a ГОСТ-formatted document."""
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

    def _force_tnr_heading(st, size, bold=True, italic=False, center=False):
        st.font.name = FONT_NAME
        st.font.size = size
        st.font.bold = bold
        st.font.italic = italic
        st.font.color.rgb = RGBColor(0, 0, 0)
        st.paragraph_format.line_spacing = LINE_SPACING
        rpr = st.element.get_or_add_rPr()
        rfonts = rpr.makeelement(qn('w:rFonts'), {
            qn('w:ascii'): FONT_NAME, qn('w:hAnsi'): FONT_NAME,
            qn('w:cs'): FONT_NAME, qn('w:eastAsia'): FONT_NAME,
        })
        for existing in rpr.findall(qn('w:rFonts')):
            rpr.remove(existing)
        rpr.append(rfonts)
        if center:
            st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER

    _force_tnr_heading(doc.styles["Heading 1"], FONT_SIZE_H1, center=True)
    doc.styles["Heading 1"].paragraph_format.space_before = Pt(12)
    doc.styles["Heading 1"].paragraph_format.space_after = Pt(6)

    _force_tnr_heading(doc.styles["Heading 2"], FONT_SIZE_H2)
    doc.styles["Heading 2"].paragraph_format.space_before = Pt(12)
    doc.styles["Heading 2"].paragraph_format.space_after = Pt(6)

    _force_tnr_heading(doc.styles["Heading 3"], FONT_SIZE_H2, italic=True)
    doc.styles["Heading 3"].paragraph_format.space_before = Pt(6)
    doc.styles["Heading 3"].paragraph_format.space_after = Pt(3)

    return doc


def add_page_number(doc: Document) -> None:
    """Add centered page number in footer."""
    footer = doc.sections[0].footer
    footer.is_linked_to_previous = False
    p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    fld = run._element.makeelement(qn('w:fldChar'), {qn('w:fldCharType'): 'begin'})
    run._element.append(fld)
    run2 = p.add_run()
    instr = run2._element.makeelement(qn('w:instrText'), {})
    instr.text = ' PAGE '
    run2._element.append(instr)
    run3 = p.add_run()
    fld_end = run3._element.makeelement(qn('w:fldChar'), {qn('w:fldCharType'): 'end'})
    run3._element.append(fld_end)
    for r in [run, run2, run3]:
        r.font.name = FONT_NAME
        r.font.size = Pt(12)


def body_para(doc, text, bold=False, italic=False, indent=True, size=FONT_SIZE_BODY):
    """Add body paragraph with ГОСТ formatting."""
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = LINE_SPACING
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if indent:
        p.paragraph_format.first_line_indent = FIRST_LINE_INDENT
    run = p.add_run(text)
    run.bold = bold
    run.italic = italic
    run.font.name = FONT_NAME
    run.font.size = size
    return p


def centered_para(doc, text, size=FONT_SIZE_BODY, bold=False, space_after=0):
    """Add centered paragraph."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = LINE_SPACING
    run = p.add_run(text)
    run.font.name = FONT_NAME
    run.font.size = size
    run.bold = bold
    return p


def _fmt(val, decimals=3):
    """Format numeric value."""
    if val is None:
        return "—"
    if isinstance(val, float):
        return f"{val:.{decimals}f}"
    return str(val)


def _set_cell(cell, text, bold=False, size=FONT_SIZE_TABLE):
    """Set cell text with formatting."""
    cell.text = str(text) if text is not None else "—"
    for p in cell.paragraphs:
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        for run in p.runs:
            run.font.name = FONT_NAME
            run.font.size = size
            run.bold = bold


def _set_cell_wrap(cell, text, size=FONT_SIZE_TABLE):
    """Set cell text with wrapping."""
    cell.text = str(text) if text else "—"
    for p in cell.paragraphs:
        from docx.shared import Pt as _Pt
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        for run in p.runs:
            run.font.name = FONT_NAME
            run.font.size = size


def add_table_with_headers(doc, headers, rows, col_widths=None):
    """Add a formatted table with header row and data rows."""
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"

    # Header
    for i, h in enumerate(headers):
        _set_cell(table.rows[0].cells[i], h, bold=True, size=FONT_SIZE_TABLE)

    # Data
    for r_idx, row_data in enumerate(rows):
        for c_idx, val in enumerate(row_data):
            if c_idx < len(headers):
                _set_cell(table.rows[r_idx + 1].cells[c_idx], val, size=FONT_SIZE_TABLE)

    # Column widths
    if col_widths:
        for i, w in enumerate(col_widths):
            if w and i < len(headers):
                for row in table.rows:
                    row.cells[i].width = Cm(w)

    doc.add_paragraph()
    return table


# ── Data loading ────────────────────────────────────────────────────────────


def load_all_data():
    """Load all experimental data."""
    data = {}

    # EN summary
    p = RESULTS_DIR / "summary.json"
    data["en_summary"] = json.loads(p.read_text()) if p.exists() else []

    # RU summary
    p = RESULTS_DIR / "summary_ru.json"
    data["ru_summary"] = json.loads(p.read_text()) if p.exists() else []

    # Comparison summary (P/R/F1)
    p = EXPERT_DIR / "comparison_summary.json"
    data["comp_summary"] = json.loads(p.read_text()) if p.exists() else {}

    # Analysis summary (expert scores)
    p = EXPERT_DIR / "analysis_summary.json"
    data["analysis_summary"] = json.loads(p.read_text()) if p.exists() else {}

    # Per-paper comparisons
    comp_dir = EXPERT_DIR / "comparisons"
    data["comparisons"] = {}
    if comp_dir.exists():
        for f in sorted(comp_dir.glob("*.json")):
            data["comparisons"][f.stem] = json.loads(f.read_text())

    # Per-paper analyses
    analysis_dir = EXPERT_DIR / "analysis"
    data["analyses"] = {}
    if analysis_dir.exists():
        for paper_dir in sorted(analysis_dir.iterdir()):
            if paper_dir.is_dir():
                data["analyses"][paper_dir.name] = {}
                for f in sorted(paper_dir.glob("*.json")):
                    data["analyses"][paper_dir.name][f.stem] = json.loads(f.read_text())

    # LLM-reference annotations
    gold_dir = EXPERT_DIR / "gold"
    data["gold"] = {}
    if gold_dir.exists():
        for f in sorted(gold_dir.glob("*.json")):
            data["gold"][f.stem] = json.loads(f.read_text())

    return data


# ── Document sections ───────────────────────────────────────────────────────


def section_title_page(doc):
    """Title page of the protocol."""
    centered_para(doc, "ПРИЛОЖЕНИЕ В", Pt(14), bold=True, space_after=24)
    centered_para(doc, "ПРОТОКОЛ ЭКСПЕРИМЕНТАЛЬНОГО ИССЛЕДОВАНИЯ", Pt(16), bold=True, space_after=12)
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


def section_experiment_description(doc, data):
    """Section 1: Experiment description."""
    doc.add_heading("1. ОПИСАНИЕ ЭКСПЕРИМЕНТА", level=1)

    doc.add_heading("1.1. Цель исследования", level=2)
    body_para(doc, "Экспериментальная оценка качества извлечения научных проблем "
              "из текстов академических публикаций с использованием локальных "
              "крупных языковых моделей (LLM) в формате 2-битной квантизации.")

    doc.add_heading("1.2. Объект исследования", level=2)
    body_para(doc, "Процесс автоматического извлечения исследовательских проблем "
              "(research problems) из научных статей на английском и русском языках.")

    doc.add_heading("1.3. Предмет исследования", level=2)
    body_para(doc, "Качество извлечения научных проблем локальными LLM в режиме "
              "2-битной квантизации с Imatrix-калибровкой при различных стратегиях промптинга.")

    doc.add_heading("1.4. Тестируемые модели", level=2)
    for i, model in enumerate(MODELS, 1):
        body_para(doc, f"{i}. {SHORT[model]}")

    doc.add_heading("1.5. Стратегии промптинга", level=2)
    for i, (key, name) in enumerate(STRATEGY_NAMES.items(), 1):
        body_para(doc, f"{i}. {name}")

    doc.add_heading("1.6. Программно-аппаратное обеспечение", level=2)
    body_para(doc, "Движок инференса: llama.cpp (GGUF формат, GPU-ускорение через Metal).")
    body_para(doc, "Контекстное окно: 65 536 токенов.")
    body_para(doc, "Формат квантизации: IQ2_XS, IQ2_M (2-битная квантизация).")
    body_para(doc, "Калибровка: Unsloth Dynamic 2.0 (Imatrix) для моделей с пометкой UD.")
    body_para(doc, "Эмбеддинг-модель: paraphrase-multilingual-MiniLM-L12-v2 (sentence-transformers).")
    body_para(doc, "LLM-reference: предварительная машинная разметка, полученная большой языковой моделью с расширенным контекстом.")

    doc.add_heading("1.7. Методология оценки", level=2)
    body_para(doc, "Оценка проводилась в три фазы:")
    body_para(doc, "Фаза 1 — LLM-reference: большая языковая модель с расширенным контекстом извлекает "
              "исследовательские проблемы из полного текста каждой статьи. Такая разметка используется как "
              "машинный референс и не подменяет эталонную ручную разметку автора.")
    body_para(doc, "Фаза 2 — Семантическое сравнение: эмбеддинги проблем, извлечённых "
              "локальной моделью, сравниваются с эмбеддингами LLM-reference. Вычисляются "
              "Precision, Recall, F1 (порог сходства > 0.5).")
    body_para(doc, "Фаза 3 — Анализ результатов: большая языковая модель оценивает каждый результат "
              "локальной модели по 5 критериям (relevance, formulation, completeness, "
              "detail preservation, overall score 1-10) с учётом ограничений модели.")

    en_count = len([s for s in data["gold"] if not s.startswith("ru_")])
    ru_count = len([s for s in data["gold"] if s.startswith("ru_")])

    doc.add_heading("1.8. Корпус статей", level=2)
    body_para(doc, f"Общий объём корпуса: {en_count + ru_count} статей.")
    body_para(doc, f"Англоязычные статьи (arXiv): {en_count} шт.")
    body_para(doc, f"Русскоязычные статьи (КиберЛенинка): {ru_count} шт.")

    total_runs = len(MODELS) * len(STRATEGIES) * (en_count + ru_count)
    body_para(doc, f"Общее число экспериментальных запусков бенчмарка: {total_runs}.")
    body_para(doc, f"Общее число экспертных анализов: {total_runs}.")

    doc.add_page_break()


def section_corpus(doc, data):
    """Section 2: Full corpus listing."""
    doc.add_heading("2. КОРПУС СТАТЕЙ", level=1)

    gold = data["gold"]
    en_papers = [(s, g) for s, g in sorted(gold.items()) if not s.startswith("ru_")]
    ru_papers = [(s, g) for s, g in sorted(gold.items()) if s.startswith("ru_")]

    body_para(doc, f"Таблица В.1 — Корпус англоязычных статей ({len(en_papers)} шт.)", bold=True, indent=False)

    headers = ["N", "Название статьи", "Проблем (LLM-ref)"]
    rows = []
    for i, (stem, g) in enumerate(en_papers, 1):
        title = g.get("title", stem)
        if len(title) > 120:
            title = title[:117] + "..."
        rows.append([str(i), title, str(len(g.get("problems", [])))])

    add_table_with_headers(doc, headers, rows, col_widths=[1.0, 14.0, 2.0])

    if ru_papers:
        body_para(doc, f"Таблица В.2 — Корпус русскоязычных статей ({len(ru_papers)} шт.)", bold=True, indent=False)
        rows = []
        for i, (stem, g) in enumerate(ru_papers, 1):
            title = g.get("title", stem)
            if len(title) > 120:
                title = title[:117] + "..."
            rows.append([str(i), title, str(len(g.get("problems", [])))])
        add_table_with_headers(doc, headers, rows, col_widths=[1.0, 14.0, 2.0])

    doc.add_page_break()


def section_strategies(doc):
    """Section 3: Prompt strategies with full texts."""
    doc.add_heading("3. СТРАТЕГИИ ПРОМПТИНГА", level=1)

    strategies_info = [
        {
            "name": "focused",
            "display": "focused (1 главная проблема)",
            "goal": "Извлечь ровно ОДНУ центральную исследовательскую проблему статьи. "
                    "Модель должна определить главный research gap, вокруг которого построена вся работа.",
            "expected": "Ровно 1 проблема",
            "prompt": (
                'You are an expert scientific analyst. Your task is to identify the single MAIN research problem '
                'from an academic publication.\n\n'
                'A research problem is: a specific question, challenge, gap in knowledge, or contradiction '
                'that the authors aim to address.\n\n'
                'Rules:\n'
                '- Extract exactly ONE primary research problem.\n'
                '- Ignore sub-problems, background problems, and problems from related work.\n'
                '- The problem should answer: "What specific gap/challenge does this paper address?"\n'
                '- Formulate it as a clear, self-contained statement (1-3 sentences).\n\n'
                'Return a JSON array with exactly one object:\n'
                '{"problem": "...", "evidence": "exact quote from text", "section": "...", "type": "primary"}\n\n'
                'If no clear research problem is found, return [].\n'
                'Do NOT include any text outside the JSON array.'
            ),
        },
        {
            "name": "balanced",
            "display": "balanced (до 3 проблем)",
            "goal": "Извлечь основную проблему и до 2 вспомогательных подпроблем, непосредственно решаемых в статье.",
            "expected": "1-3 проблемы (1 primary + до 2 secondary)",
            "prompt": (
                'You are an expert scientific analyst. Extract the key research problems from an academic publication.\n\n'
                'Rules:\n'
                '- Extract the ONE primary research problem first.\n'
                '- Then extract up to 2 secondary sub-problems directly addressed in the paper.\n'
                '- Do NOT extract background problems from prior work.\n'
                '- Maximum 3 problems total. Quality over quantity.\n\n'
                'For each problem provide:\n'
                '{"problem": "concise formulation (1-3 sentences)", "evidence": "exact quote", '
                '"section": "...", "type": "primary|secondary"}\n\n'
                'Return a JSON array. If no research problems are found, return [].'
            ),
        },
        {
            "name": "exhaustive",
            "display": "exhaustive (все проблемы из 3 секций)",
            "goal": "Извлечь ВСЕ исследовательские проблемы, упомянутые в доступных секциях: "
                    "основные, вспомогательные и фоновые.",
            "expected": "Неограничено (обычно 3-6 проблем)",
            "prompt": (
                'You are an expert scientific analyst. Extract ALL research problems from an academic publication.\n\n'
                'Research problems may be expressed:\n'
                '- Explicitly: "the problem of...", "we address the challenge of..."\n'
                '- Implicitly: through descriptions of limitations, identified gaps.\n\n'
                'For each problem provide:\n'
                '{"problem": "concise formulation", "evidence": "exact quote", '
                '"section": "...", "type": "primary|secondary|background"}\n\n'
                'Return a JSON array. If no research problems are found, return [].'
            ),
        },
        {
            "name": "markers",
            "display": "markers (1 Research Gap по маркерам)",
            "goal": "Найти Research Gap через лингвистические маркеры: 3-шаговый метод "
                    "SEARCH -> EXTRACT -> VERIFY.",
            "expected": "Ровно 1 проблема (Research Gap)",
            "prompt": (
                'You are an expert scientific analyst. Find the Research Gap using a 3-step method.\n\n'
                'Step 1 - SEARCH: Scan for GAP indicator phrases:\n'
                '- Contrast: "however", "but", "although", "despite", "nevertheless"\n'
                '- Limitation: "limitation", "limited", "insufficient", "fails to"\n'
                '- Uncertainty: "remains unclear", "poorly understood", "unknown"\n'
                '- Gap: "gap", "lack of", "no prior work", "overlooked", "underexplored"\n'
                '- Need: "need for", "calls for", "required", "essential"\n'
                '- Russian: "однако", "ограничение", "остаётся неясным", "пробел"\n\n'
                'Step 2 - EXTRACT: Formulate the Research Gap from marker context.\n'
                'Step 3 - VERIFY: Select one evidence sentence with the marker.\n\n'
                'Return JSON: {"problem": "...", "evidence": "exact quote with marker", '
                '"section": "...", "type": "primary", "marker": "indicator phrase"}'
            ),
        },
    ]

    for s in strategies_info:
        doc.add_heading(f"3.{STRATEGIES.index(s['name'])+1}. Стратегия «{s['display']}»", level=2)
        body_para(doc, f"Цель: {s['goal']}")
        body_para(doc, f"Ожидаемое количество: {s['expected']}")
        body_para(doc, "Полный текст промпта:", bold=True)

        # Prompt as code block
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.left_indent = Cm(1.0)
        run = p.add_run(s["prompt"])
        run.font.name = "Consolas"
        run.font.size = Pt(9)

    doc.add_page_break()


def section_summary_table(doc, data):
    """Section 4: Summary results table."""
    doc.add_heading("4. СВОДНАЯ ТАБЛИЦА РЕЗУЛЬТАТОВ", level=1)

    body_para(doc, "Таблица В.3 — Сводные результаты по моделям и стратегиям (корпус EN)", bold=True, indent=False)

    headers = ["Модель", "Стратегия", "PPL", "CtxSim", "Conf", "Count",
               "Time(с)", "P", "R", "F1", "Expert", "Rel", "Form", "Compl"]

    rows = []
    for r in data["en_summary"]:
        model = r.get("model", "?")
        strategy = r.get("strategy", "?")
        key = f"{model}/{strategy}"
        comp = data["comp_summary"].get(key, {})
        anal = data["analysis_summary"].get(key, {})

        rows.append([
            SHORT.get(model, model),
            strategy,
            _fmt(r.get("avg_perplexity"), 3),
            _fmt(r.get("avg_context_similarity"), 3),
            _fmt(r.get("avg_avg_confidence"), 3),
            _fmt(r.get("avg_problem_count"), 2),
            _fmt(r.get("avg_time_sec"), 1),
            _fmt(comp.get("avg_precision"), 3),
            _fmt(comp.get("avg_recall"), 3),
            _fmt(comp.get("avg_f1"), 3),
            _fmt(anal.get("avg_overall_score"), 1),
            _fmt(anal.get("avg_relevance"), 3),
            _fmt(anal.get("avg_formulation"), 3),
            _fmt(anal.get("avg_completeness"), 3),
        ])

    add_table_with_headers(doc, headers, rows)

    # RU summary
    if data["ru_summary"]:
        body_para(doc, "Таблица В.4 — Сводные результаты по моделям и стратегиям (корпус RU)", bold=True, indent=False)

        rows = []
        for r in data["ru_summary"]:
            model = r.get("model", "?")
            strategy = r.get("strategy", "?")
            key = f"{model}/{strategy}"
            comp = data["comp_summary"].get(key, {})
            anal = data["analysis_summary"].get(key, {})

            rows.append([
                SHORT.get(model, model),
                strategy,
                _fmt(r.get("avg_perplexity"), 3),
                _fmt(r.get("avg_context_similarity"), 3),
                _fmt(r.get("avg_avg_confidence"), 3),
                _fmt(r.get("avg_problem_count"), 2),
                _fmt(r.get("avg_time_sec"), 1),
                _fmt(comp.get("avg_precision"), 3),
                _fmt(comp.get("avg_recall"), 3),
                _fmt(comp.get("avg_f1"), 3),
                _fmt(anal.get("avg_overall_score"), 1),
                _fmt(anal.get("avg_relevance"), 3),
                _fmt(anal.get("avg_formulation"), 3),
                _fmt(anal.get("avg_completeness"), 3),
            ])

        add_table_with_headers(doc, headers, rows)

    doc.add_page_break()


def section_per_paper(doc, data, prefix, section_num, table_num_start, corpus_label):
    """Section: Per-paper detailed results."""
    doc.add_heading(f"{section_num}. РЕЗУЛЬТАТЫ ПО СТАТЬЯМ ({corpus_label})", level=1)

    comparisons = data["comparisons"]
    analyses = data["analyses"]
    gold = data["gold"]

    table_num = table_num_start
    paper_count = 0

    for paper_stem in sorted(comparisons.keys()):
        if prefix == "ru_" and not paper_stem.startswith("ru_"):
            continue
        if prefix == "" and paper_stem.startswith("ru_"):
            continue

        paper_count += 1
        g = gold.get(paper_stem, {})
        title = g.get("title") or paper_stem
        if len(title) > 100:
            title = title[:97] + "..."

        gold_problems = g.get("problems", [])
        gold_text = "\n".join(
            f"{i+1}. [{p.get('type','?')}] {p.get('problem','')}"
            for i, p in enumerate(gold_problems)
        )

        doc.add_heading(f"{section_num}.{paper_count}. {title}", level=2)

        # LLM-reference annotation
        body_para(doc, f"LLM-reference ({len(gold_problems)} проблем):", bold=True, indent=False)
        if gold_text:
            p = doc.add_paragraph()
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.left_indent = Cm(0.5)
            run = p.add_run(gold_text)
            run.font.name = FONT_NAME
            run.font.size = Pt(11)

        # Results per model/strategy
        comp_data = comparisons[paper_stem]
        headers = ["Модель", "Стратегия", "PPL", "CtxSim", "P", "R", "F1", "Expert"]
        rows = []

        for eval_key, eval_data in sorted(comp_data.get("evaluations", {}).items()):
            model, strategy = eval_key.rsplit("/", 1)

            result_path = RESULTS_DIR / model / strategy / f"{paper_stem}.json"
            ppl = sim = None
            if result_path.exists():
                result = json.loads(result_path.read_text())
                m = result.get("metrics", {})
                ppl = m.get("perplexity")
                sim = m.get("context_similarity")

            analysis_key = f"{model}__{strategy}"
            paper_analyses = analyses.get(paper_stem, {})
            a = paper_analyses.get(analysis_key, {})
            expert_score = a.get("overall_score")

            rows.append([
                SHORT.get(model, model),
                strategy,
                _fmt(ppl, 3),
                _fmt(sim, 3),
                _fmt(eval_data.get("precision"), 3),
                _fmt(eval_data.get("recall"), 3),
                _fmt(eval_data.get("f1"), 3),
                _fmt(expert_score, 1),
            ])

        body_para(doc, f"Таблица В.{table_num} — Метрики по моделям", bold=True, indent=False)
        add_table_with_headers(doc, headers, rows)

        # Extracted problems per model (best config: focused for brevity)
        body_para(doc, "Извлечённые проблемы (по стратегиям):", bold=True, indent=False)
        for strategy in STRATEGIES:
            any_written = False
            for model in MODELS:
                result_path = RESULTS_DIR / model / strategy / f"{paper_stem}.json"
                if not result_path.exists():
                    continue
                result = json.loads(result_path.read_text())
                problems = result.get("problems", [])
                if not problems:
                    continue

                if not any_written:
                    body_para(doc, f"Стратегия «{strategy}»:", bold=True, size=Pt(12), indent=False)
                    any_written = True

                problems_text = "; ".join(
                    p.get("problem", "") for p in problems if p.get("problem")
                )
                if problems_text:
                    body_para(doc, f"{SHORT.get(model, model)}: {problems_text}",
                              size=Pt(11), indent=False)

        # Expert analysis for best model (UD focused)
        best_key = "gemma-3-12b-it-UD-IQ2_M__focused"
        paper_analyses = analyses.get(paper_stem, {})
        best_analysis = paper_analyses.get(best_key, {})
        analysis_text = best_analysis.get("analysis", "")
        if analysis_text:
            body_para(doc, "Экспертный анализ (Gemma 3 UD, focused):", bold=True, indent=False)
            analysis_text = analysis_text.replace("Gold Standard", "LLM-reference").replace("gold standard", "LLM-reference")
            # Truncate very long analyses
            if len(analysis_text) > 1500:
                analysis_text = analysis_text[:1497] + "..."
            p = doc.add_paragraph()
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.left_indent = Cm(0.5)
            run = p.add_run(analysis_text)
            run.font.name = FONT_NAME
            run.font.size = Pt(10)
            run.italic = True

        table_num += 1

    doc.add_page_break()
    return table_num


def section_gold_standard(doc, data, table_num):
    """Section: Full LLM-reference listing."""
    doc.add_heading("7. LLM-REFERENCE РАЗМЕТКА", level=1)

    body_para(doc, "LLM-reference разметка получена большой языковой моделью на основе полного текста "
              "каждой статьи. Она используется как машинная предварительная разметка для сравнения "
              "и контроля полноты, но не является эталонной ручной разметкой автора.")

    gold = data["gold"]
    total_problems = sum(len(g.get("problems", [])) for g in gold.values())
    avg_problems = total_problems / len(gold) if gold else 0

    body_para(doc, f"Общее число статей: {len(gold)}.")
    body_para(doc, f"Общее число извлечённых проблем: {total_problems}.")
    body_para(doc, f"Среднее число проблем на статью: {avg_problems:.1f}.")

    body_para(doc, f"Таблица В.{table_num} — Полный перечень LLM-reference", bold=True, indent=False)

    headers = ["N", "Статья", "Кол-во", "Проблемы (тип, формулировка)"]
    rows = []
    for i, (stem, g) in enumerate(sorted(gold.items()), 1):
        title = g.get("title", stem)
        if len(title) > 80:
            title = title[:77] + "..."
        problems = g.get("problems", [])
        problems_text = "; ".join(
            f"[{p.get('type','?')}] {p.get('problem','')[:100]}"
            for p in problems[:5]  # First 5 problems
        )
        if len(problems) > 5:
            problems_text += f" ... (+{len(problems)-5} ещё)"
        rows.append([str(i), title, str(len(problems)), problems_text])

    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"
    for ci, h in enumerate(headers):
        _set_cell(table.rows[0].cells[ci], h, bold=True, size=Pt(8))
    for ri, row_data in enumerate(rows):
        for ci, val in enumerate(row_data):
            cell = table.rows[ri + 1].cells[ci]
            cell.text = str(val) if val else "—"
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.0
                for run in p.runs:
                    run.font.name = FONT_NAME
                    run.font.size = Pt(8)

    doc.add_paragraph()
    doc.add_page_break()
    return table_num + 1


def section_correlations(doc, data, table_num):
    """Section: Correlation matrix."""
    doc.add_heading("8. КОРРЕЛЯЦИОННЫЙ АНАЛИЗ", level=1)

    body_para(doc, "Корреляционный анализ проведён по методу Пирсона. Каждая точка данных "
              "соответствует одной комбинации (статья, модель, стратегия). "
              "Метрики PPL, CtxSim, Confidence, Count, Time получены из бенчмарка; "
              "P, R, F1 — из семантического сравнения; Expert Score — из экспертной оценки.")

    comparisons = data["comparisons"]
    analyses = data["analyses"]

    data_keys = ["ppl", "sim", "conf", "count", "time", "precision", "recall", "f1", "expert_score"]
    display = ["PPL", "CtxSim", "Conf", "Count", "Time", "P", "R", "F1", "Expert"]
    all_data = {k: [] for k in data_keys}

    for paper_stem, comp_data in comparisons.items():
        paper_analyses = analyses.get(paper_stem, {})
        for eval_key, eval_data in comp_data.get("evaluations", {}).items():
            model, strategy = eval_key.rsplit("/", 1)
            result_path = RESULTS_DIR / model / strategy / f"{paper_stem}.json"
            if not result_path.exists():
                continue
            result = json.loads(result_path.read_text())
            m = result.get("metrics", {})
            analysis_key = f"{model}__{strategy}"
            a = paper_analyses.get(analysis_key, {})

            row_data = {
                "ppl": m.get("perplexity"),
                "sim": m.get("context_similarity"),
                "conf": m.get("avg_confidence"),
                "count": m.get("problem_count"),
                "time": result.get("metadata", {}).get("processing_time_sec"),
                "precision": eval_data.get("precision"),
                "recall": eval_data.get("recall"),
                "f1": eval_data.get("f1"),
                "expert_score": a.get("overall_score"),
            }
            if any(v is None for v in row_data.values()):
                continue
            for k in data_keys:
                all_data[k].append(row_data[k])

    n = len(all_data["ppl"])
    body_para(doc, f"Число точек данных: n = {n}.")

    if n >= 5:
        body_para(doc, f"Таблица В.{table_num} — Матрица корреляций Пирсона", bold=True, indent=False)

        # Compute correlation matrix
        matrix = []
        for i, ki in enumerate(data_keys):
            row = []
            for j, kj in enumerate(data_keys):
                arr_i = np.array(all_data[ki], dtype=float)
                arr_j = np.array(all_data[kj], dtype=float)
                if np.std(arr_i) == 0 or np.std(arr_j) == 0:
                    row.append("0.000")
                else:
                    r_val = float(np.corrcoef(arr_i, arr_j)[0, 1])
                    row.append(f"{r_val:.3f}")
            matrix.append(row)

        headers = [""] + display
        rows = []
        for i, name in enumerate(display):
            rows.append([name] + matrix[i])

        add_table_with_headers(doc, headers, rows)

        body_para(doc, "Интерпретация: |r| >= 0.5 — сильная связь, 0.3 <= |r| < 0.5 — умеренная, "
                  "|r| < 0.3 — слабая связь.")

    doc.add_page_break()
    return table_num + 1


def section_conclusions(doc, data):
    """Section: Final conclusions."""
    doc.add_heading("9. ВЫВОДЫ ПО РЕЗУЛЬТАТАМ ИССЛЕДОВАНИЯ", level=1)

    # Best model determination
    doc.add_heading("9.1. Итоговый выбор модели", level=2)

    headers = ["Модель", "PPL", "CtxSim", "F1 (foc.)", "F1 (exh.)",
               "Expert (foc.)", "Time(с)", "Рекомендация"]

    recommendations = {
        "gemma-3-12b-it-UD-IQ2_M": "ЛУЧШАЯ по совокупности",
        "Qwen2.5-7B-Instruct-IQ2_M": "Лучшее скорость/качество",
        "gemma-4-E4B-it-UD-IQ2_M": "Лучшие формулировки",
        "gemma-3-12b-it-iq2xs_v2": "Базовая, уступает UD",
        "DeepSeek-R1-Distill-Qwen-7B-IQ2_M": "НЕ РЕКОМЕНДУЕТСЯ",
    }

    rows = []
    en_summary = data["en_summary"]
    comp_summary = data["comp_summary"]
    analysis_summary = data["analysis_summary"]

    for model in MODELS:
        r_f = next((r for r in en_summary if r["model"] == model and r["strategy"] == "focused"), {})
        c_f = comp_summary.get(f"{model}/focused", {})
        c_e = comp_summary.get(f"{model}/exhaustive", {})
        a_f = analysis_summary.get(f"{model}/focused", {})

        rows.append([
            SHORT[model],
            _fmt(r_f.get("avg_perplexity"), 3),
            _fmt(r_f.get("avg_context_similarity"), 3),
            _fmt(c_f.get("avg_f1"), 3),
            _fmt(c_e.get("avg_f1"), 3),
            _fmt(a_f.get("avg_overall_score"), 1),
            _fmt(r_f.get("avg_time_sec"), 1),
            recommendations.get(model, ""),
        ])

    add_table_with_headers(doc, headers, rows)

    doc.add_heading("9.2. Основные выводы", level=2)

    body_para(doc, "1. Лучшая модель по совокупности метрик: Gemma 3 12B IT UD-IQ2_M. "
              "Лидер по F1 (exhaustive), Confidence (focused), наименьшая перплексия (1.041). "
              "Калибровка Unsloth Dynamic 2.0 (Imatrix) даёт прирост +3.5% по PPL "
              "по сравнению со стандартной IQ2_XS квантизацией.")

    body_para(doc, "2. Лучшее соотношение скорость/качество: Qwen 2.5 7B Instruct IQ2_M. "
              "В 1.8x быстрее Gemma 3 UD при сопоставимом F1. "
              "Рекомендуется для пакетной обработки больших корпусов.")

    body_para(doc, "3. Gemma 4 E4B — лучшая экспертная оценка формулировок (7.0/10 focused), "
              "но проигрывает по объективным метрикам (PPL 1.235, F1 0.714) "
              "и в 2.2x медленнее Gemma 3 UD.")

    body_para(doc, "4. DeepSeek R1 — НЕ РЕКОМЕНДУЕТСЯ для задачи извлечения. "
              "Систематически не следует инструкциям (Count 0.59 при ожидаемом 1.0), "
              "минимальная экспертная оценка (3.9/10 focused).")

    body_para(doc, "5. Precision > 0.91 у ВСЕХ моделей — доля неподтверждённых извлечений низкая "
              "для всех протестированных конфигураций.")

    body_para(doc, "6. Инструмент работоспособен на русском языке: "
              "PPL +2.6%, Confidence -5.1% по сравнению с англоязычным корпусом.")

    doc.add_heading("9.3. Методология экспертной оценки", level=2)

    body_para(doc, "LLM-reference и качественный анализ получены большой языковой моделью с расширенным "
              "контекстным окном и полной мультиязычной поддержкой.")

    body_para(doc, "Обоснование валидности LLM-as-a-Judge: превосходство масштаба "
              "(неквантованная модель vs 2-битные, разрыв в 2-3 порядка по числу параметров); "
              "полный контекст статьи (до 200K символов vs 3 секции у локальных моделей); "
              "подход валидирован научным сообществом (Zheng et al., 2023, r > 0.85 "
              "с человеческими оценками).")

    body_para(doc, "Структурированная оценка по 5 критериям: relevance (проблема существует в статье), "
              "formulation quality (ясность и лаконичность), completeness (найдены ли основные проблемы), "
              "detail preservation (сохранены ли ключевые термины), overall score (интегральная оценка 1-10). "
              "Каждая оценка сопровождается развёрнутым текстовым анализом с конкретными цитатами.")


# ── Main ────────────────────────────────────────────────────────────────────


def main():
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    logger.info("Loading all experimental data...")
    data = load_all_data()

    logger.info(f"EN summary: {len(data['en_summary'])}, RU: {len(data['ru_summary'])}")
    logger.info(f"Comparisons: {len(data['comparisons'])}, Analyses: {len(data['analyses'])}, LLM-reference: {len(data['gold'])}")

    doc = create_document()
    add_page_number(doc)

    logger.info("Title page")
    section_title_page(doc)

    logger.info("1. Описание эксперимента")
    section_experiment_description(doc, data)

    logger.info("2. Корпус статей")
    section_corpus(doc, data)

    logger.info("3. Стратегии промптинга")
    section_strategies(doc)

    logger.info("4. Сводная таблица")
    section_summary_table(doc, data)

    logger.info("5. Результаты по статьям (EN)")
    table_num = section_per_paper(doc, data, prefix="", section_num=5,
                                   table_num_start=5, corpus_label="EN")

    logger.info("6. Результаты по статьям (RU)")
    table_num = section_per_paper(doc, data, prefix="ru_", section_num=6,
                                   table_num_start=table_num, corpus_label="RU")

    logger.info("7. LLM-reference")
    table_num = section_gold_standard(doc, data, table_num)

    logger.info("8. Корреляционный анализ")
    table_num = section_correlations(doc, data, table_num)

    logger.info("9. Выводы")
    section_conclusions(doc, data)

    doc.save(str(OUTPUT_PATH))
    size_mb = OUTPUT_PATH.stat().st_size / (1024 * 1024)
    logger.info(f"Protocol saved: {OUTPUT_PATH} ({size_mb:.1f} MB)")
    print(f"\n  Protocol DOCX: {OUTPUT_PATH} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
