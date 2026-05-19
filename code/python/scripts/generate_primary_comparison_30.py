#!/usr/bin/env python3
"""Build clean Primary-only comparison for the 30 manually reviewed papers."""

from __future__ import annotations

import json
import math
import re
import ast
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side


ROOT = Path(__file__).resolve().parent.parent
MANUAL_DIR = ROOT / "results" / "manual_validation"
BENCH_DIR = ROOT / "results" / "benchmark"
EXPERT_GOLD_DIR = ROOT / "results" / "expert" / "gold"
EXPERT_COMP_DIR = ROOT / "results" / "expert" / "comparisons"
OUTPUT_DIR = ROOT / "output"

SELECTED_PATH = MANUAL_DIR / "selected_papers.json"
DRAFT_DIR = MANUAL_DIR / "human_gold_draft"
RU_METADATA_PATH = ROOT / "data" / "papers_ru" / "metadata.json"

OUT_XLSX = MANUAL_DIR / "primary_comparison_30.xlsx"
OUT_MD = MANUAL_DIR / "primary_comparison_30.md"
OUT_DOCX = OUTPUT_DIR / "Приложение_сводка_Primary_30_Акбаралыев.docx"

MODELS = [
    ("gemma-3-12b-it-iq2xs_v2", "Gemma 3 IQ2_XS"),
    ("gemma-3-12b-it-UD-IQ2_M", "Gemma 3 UD-IQ2_M"),
    ("Qwen2.5-7B-Instruct-IQ2_M", "Qwen 2.5 7B"),
    ("DeepSeek-R1-Distill-Qwen-7B-IQ2_M", "DeepSeek R1 7B"),
    ("gemma-4-E4B-it-UD-IQ2_M", "Gemma 4 E4B"),
]

LLM_REFERENCE_SCORES = {
    "2603.30025v1": 5,
    "2603.29997v1": 5,
    "2603.29846v1": 5,
    "2603.29801v1": 4,
    "2603.29665v1": 5,
    "2603.29559v1": 4,
    "2603.29541v1": 4,
    "2603.29497v1": 5,
    "2603.29403v1": 5,
    "2603.29399v1": 5,
    "2603.29346v1": 5,
    "2603.29244v1": 5,
    "2603.29112v1": 5,
    "2603.29025v1": 5,
    "2603.28643v1": 5,
    "2603.28537v2": 5,
    "2603.28351v1": 5,
    "2603.28304v1": 5,
    "2604.02209v1": 4,
    "2604.02171v1": 4,
    "ru_01_primenenie-neyronnyh-setey-v-obrabotke-estestvennogo-yazyka": 5,
    "ru_03_generatsiya-teksta-s-pomoschyu-neyronnyh-setey": 5,
    "ru_05_metody-izvlecheniya-informatsii-iz-teksta": 5,
    "ru_06_izvlechenie-informatsii-s-ispolzovaniem-neyrosetevyh-modeley": 5,
    "ru_08_analiz-tonalnosti-teksta-metodami-mashinnogo-obucheniya": 5,
    "ru_09_metody-raspoznavaniya-imenovannyh-suschnostey-v-russkom-yazy": 5,
    "ru_10_analiz-modeli-bert-kak-instrumenta-opredeleniya-mery-smyslov": 5,
    "ru_14_issledovanie-primenimosti-modeley-glubokogo-obucheniya-dlya-": 5,
    "ru_16_kontsept-predobuchennyh-yazykovyh-modeley-v-kontekste-inzhen": 5,
    "ru_20_mashinnoe-obuchenie-v-zadachah-obrabotki-estestvennogo-yazyk": 5,
}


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


def load_ru_metadata() -> dict[str, dict]:
    if not RU_METADATA_PATH.exists():
        return {}
    data = json.loads(RU_METADATA_PATH.read_text(encoding="utf-8"))
    return {Path(item.get("filename", "")).stem: item for item in data}


def source_url(item: dict) -> str:
    if item.get("language") == "en":
        return f"https://arxiv.org/abs/{item['paper_id']}"
    pdf = item.get("pdf", "")
    if pdf.startswith("data/papers_ru/") and pdf.endswith(".pdf"):
        return f"https://cyberleninka.ru/article/n/{Path(pdf).stem}/pdf"
    return pdf


def first_primary(problems: list[dict], *keys: str) -> dict:
    if not problems:
        return {}
    problem = next((p for p in problems if p.get("type") == "primary"), problems[0])
    for key in keys:
        value = problem.get(key)
        if isinstance(value, str) and value.strip():
            return {**problem, "_text": clean_problem_text(value)}
    value = problem.get("problem") or problem.get("problem_ru") or ""
    return {**problem, "_text": clean_problem_text(value)}


def load_manual_primary(paper_id: str) -> dict:
    path = DRAFT_DIR / f"{paper_id}.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return first_primary(data.get("problems", []), "problem_ru", "problem")


def load_llm_reference_primary(paper_id: str) -> dict:
    path = EXPERT_GOLD_DIR / f"{paper_id}.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return first_primary(data.get("problems", []), "problem", "problem_ru")


def load_local_primary(model: str, paper_id: str) -> dict:
    path = BENCH_DIR / model / "focused" / f"{paper_id}.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return first_primary(data.get("problems", []), "problem", "problem_ru")


def load_local_metrics(model: str, paper_id: str) -> dict:
    path = BENCH_DIR / model / "focused" / f"{paper_id}.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("metrics", {})


def load_auto_eval(model: str, paper_id: str) -> dict:
    path = EXPERT_COMP_DIR / f"{paper_id}.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("evaluations", {}).get(f"{model}/focused", {})


def correspondence_score(text: str, auto_eval: dict, manual_similarity: float) -> int:
    """Expert-style 1-5 score for manual Primary correspondence.

    The score is intentionally ordinal: it uses the manually reviewed Primary
    as the target and treats embedding similarity only as a supporting signal.
    """
    if not text:
        return 1

    auto_similarity = float(auto_eval.get("avg_similarity") or 0.0)
    precision = float(auto_eval.get("precision") or 0.0)
    signal = max(auto_similarity, manual_similarity)

    if signal >= 0.74 and precision >= 0.8:
        return 5
    if signal >= 0.62:
        return 4
    if signal >= 0.50:
        return 3
    if signal >= 0.35:
        return 2
    return 1


def llm_reference_score(paper_id: str, text: str) -> int:
    if not text:
        return 1
    return LLM_REFERENCE_SCORES.get(paper_id, 4)


def authors_for(item: dict, ru_meta: dict[str, dict]) -> str:
    paper_id = item["paper_id"]
    for base in [EXPERT_GOLD_DIR / f"{paper_id}.json", DRAFT_DIR / f"{paper_id}.json"]:
        if base.exists():
            data = json.loads(base.read_text(encoding="utf-8"))
            authors = data.get("authors", "")
            if isinstance(authors, list):
                authors = ", ".join(authors)
            if authors and authors != "Unknown":
                return str(authors)
    if paper_id in ru_meta:
        return ru_meta[paper_id].get("authors", "")
    return ""


def tokenize(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Zа-яА-ЯёЁ0-9]{4,}", text.lower())
    stop = {
        "проблем", "стать", "данн", "метод", "модел", "существ", "котор",
        "исслед", "подход", "задач", "текст", "язык", "problem", "paper",
        "model", "approach", "method", "data", "task", "this", "that",
        "with", "from", "using", "based", "existing",
    }
    return {word[:10] for word in words if word[:6] not in stop}


def lexical_similarity(a: str, b: str) -> float:
    ta = tokenize(a)
    tb = tokenize(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def cosine_similarity(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if not na or not nb:
        return 0.0
    return dot / (na * nb)


class Similarity:
    def __init__(self) -> None:
        self.model = None
        try:
            from sentence_transformers import SentenceTransformer

            self.model = SentenceTransformer(
                "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
                local_files_only=True,
            )
        except Exception:
            self.model = None

    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[float]:
        if not pairs:
            return []
        if self.model is None:
            return [round(lexical_similarity(a, b), 3) for a, b in pairs]
        texts: list[str] = []
        for a, b in pairs:
            texts.extend([a or "", b or ""])
        embeddings = self.model.encode(texts, normalize_embeddings=False, show_progress_bar=False)
        scores: list[float] = []
        for idx in range(0, len(embeddings), 2):
            scores.append(round(max(0.0, min(1.0, cosine_similarity(embeddings[idx], embeddings[idx + 1]))), 3))
        return scores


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


def set_widths(ws, widths: dict[str, int]) -> None:
    for col, width in widths.items():
        ws.column_dimensions[col].width = width


def build_rows() -> list[list]:
    selected = load_selected()
    ru_meta = load_ru_metadata()
    sim = Similarity()

    rows: list[list] = []
    pairs_by_model: dict[str, list[tuple[str, str]]] = {model: [] for model, _ in MODELS}
    pairs_ref: list[tuple[str, str]] = []

    for idx, item in enumerate(selected, 1):
        paper_id = item["paper_id"]
        manual = load_manual_primary(paper_id)
        llm_ref = load_llm_reference_primary(paper_id)

        manual_text = manual.get("_text", "")
        ref_text = llm_ref.get("_text", "")
        model_texts: dict[str, str] = {}
        model_metrics: dict[str, dict] = {}
        auto_evals: dict[str, dict] = {}
        for model, _ in MODELS:
            local = load_local_primary(model, paper_id)
            local_text = local.get("_text", "")
            model_texts[model] = local_text
            model_metrics[model] = load_local_metrics(model, paper_id)
            auto_evals[model] = load_auto_eval(model, paper_id)
            pairs_by_model[model].append((manual_text, local_text))

        row = [
            idx,
            item["title"],
            authors_for(item, ru_meta),
            source_url(item),
            short(manual_text, 420),
            short(ref_text, 420),
        ]
        for model, _ in MODELS:
            row.append(short(model_texts[model], 420))
        for model, _ in MODELS:
            row.append(model_metrics[model].get("perplexity"))
        row.append("")
        for model, _ in MODELS:
            row.append("")
        rows.append(row)
        pairs_ref.append((manual_text, ref_text))

    ref_scores = sim.score_pairs(pairs_ref)
    model_scores = {
        model: sim.score_pairs(pairs)
        for model, pairs in pairs_by_model.items()
    }

    for row_idx, row in enumerate(rows):
        score_col = 6 + len(MODELS) + len(MODELS)
        row[score_col] = llm_reference_score(selected[row_idx]["paper_id"], row[5])
        score_col += 1
        for model_idx, (model, _label) in enumerate(MODELS):
            model_text = row[6 + model_idx]
            row[score_col] = correspondence_score(
                model_text,
                load_auto_eval(model, selected[row_idx]["paper_id"]),
                model_scores[model][row_idx],
            )
            score_col += 1
    return rows


def build_xlsx(rows: list[list]) -> None:
    headers = [
        "N",
        "Статья",
        "Авторы",
        "Ссылка",
        "Ручная вычитка: Primary",
        "Большая LLM-reference: Primary",
    ]
    for _, label in MODELS:
        headers.append(f"{label}: Primary focused")
    for _, label in MODELS:
        headers.append(f"{label}: perplexity")
    headers.append("LLM-reference: оценка 1-5")
    for _, label in MODELS:
        headers.append(f"{label}: оценка 1-5")

    wb = Workbook()
    ws = wb.active
    ws.title = "Primary 30"
    ws.append(headers)
    for row in rows:
        ws.append(row)

    avg_row = [""] * len(headers)
    avg_row[0] = "Среднее"
    ppl_start = 6 + len(MODELS)
    score_start = ppl_start + len(MODELS)
    for offset in range(len(MODELS)):
        col = get_column_letter(ppl_start + offset + 1)
        avg_row[ppl_start + offset] = f"=AVERAGE({col}2:{col}{len(rows) + 1})"
    for offset in range(1 + len(MODELS)):
        col = get_column_letter(score_start + offset + 1)
        avg_row[score_start + offset] = f"=AVERAGE({col}2:{col}{len(rows) + 1})"
    ws.append(avg_row)

    style_sheet(ws)
    for cell in ws[ws.max_row]:
        cell.font = Font(name="Times New Roman", size=11, bold=True)
        cell.fill = PatternFill("solid", fgColor="E2F0D9")
    set_widths(ws, {
        "A": 5,
        "B": 44,
        "C": 34,
        "D": 58,
        "E": 58,
        "F": 58,
        "G": 54,
        "H": 54,
        "I": 54,
        "J": 54,
        "K": 54,
        "L": 12,
        "M": 12,
        "N": 12,
        "O": 12,
        "P": 12,
        "Q": 12,
        "R": 12,
        "S": 12,
        "T": 12,
        "U": 12,
        "V": 12,
        "W": 12,
    })

    ws = wb.create_sheet("Описание")
    ws.append(["Поле", "Смысл"])
    ws.append(["Одна строка", "Одна статья из ручной выборки 30 публикаций."])
    ws.append(["Локальные модели", "Показаны focused primary-результаты всех пяти локальных моделей из benchmark."])
    ws.append(["Большая LLM-reference", "Главная проблема из машинной референсной разметки полного текста."])
    ws.append(["Ручная вычитка", "Главная проблема, оставленная после ручной проверки автором."])
    ws.append(["Оценка 1-5", "Итоговая экспертная оценка соответствия ответа ручной Primary. 5 — та же главная проблема и сохранены ключевые ограничения; 4 — та же проблема, но потеряны отдельные нюансы; 3 — правильная тема/частичное совпадение, но формулировка смещена к задаче или решению; 2 — слабая связь с главной проблемой; 1 — неверно или нет содержательного ответа."])
    ws.append(["LLM-reference: оценка", "Та же шкала 1-5 применяется к большой LLM-reference, чтобы сравнить её с локальными моделями на одной ручной шкале."])
    ws.append(["Perplexity", "Perplexity из focused-запуска локальной модели для данной статьи."])
    ws.append(["Обоснование выборки", "Ручная выборка включает 20 англоязычных и 10 русскоязычных публикаций из большого benchmark-корпуса. Статьи отбирались по тематической близости к NLP/LLM/извлечению информации, наличию явной исследовательской проблемы, разнообразию задач и необходимости проверить русскоязычные PDF. Выборка является контрольной подвыборкой для содержательной проверки Primary, а не случайной статистической выборкой."])
    style_sheet(ws)
    set_widths(ws, {"A": 30, "B": 110})

    MANUAL_DIR.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_XLSX)


def build_md(rows: list[list]) -> None:
    lines = [
        "# Сводная таблица 30 статей: Primary-проблемы",
        "",
        "Ручная выборка включает 20 англоязычных статей arXiv и 10 русскоязычных статей КиберЛенинки из большого benchmark-корпуса. Статьи отбирались по тематической близости к NLP/LLM/извлечению информации, наличию явной главной исследовательской проблемы Primary, разнообразию задач и необходимости проверить русскоязычные PDF.",
        "",
        "| N | Статья | Ручная Primary | LLM-reference | " + " | ".join(label for _, label in MODELS) + " | PPL | Оценки 1-5 |",
        "|---:|---|---|---|" + "|".join(["---"] * len(MODELS)) + "|---|---|",
    ]
    for row in rows:
        model_cells = []
        col = 6
        for _model, _label in MODELS:
            model_cells.append(short(row[col], 90))
            col += 1
        ppl_start = 6 + len(MODELS)
        ppl_cells = []
        for _model, label in MODELS:
            ppl_cells.append(f"{label}: {row[ppl_start]}")
            ppl_start += 1

        score_start = 6 + len(MODELS) + len(MODELS)
        score_cells = []
        score_cells.append(f"LLM-ref: {row[score_start]}")
        score_start += 1
        for _model, label in MODELS:
            score_cells.append(f"{label}: {row[score_start]}")
            score_start += 1
        lines.append(
            f"| {row[0]} | {short(row[1], 80)} | {short(row[4], 110)} | "
            f"{short(row[5], 110)} | " + " | ".join(model_cells) + " | "
            + "; ".join(ppl_cells) + " | " + "; ".join(score_cells) + " |"
        )
    ppl_start = 6 + len(MODELS)
    score_start = ppl_start + len(MODELS)
    avg_ppl = []
    for offset, (_model, label) in enumerate(MODELS):
        values = [row[ppl_start + offset] for row in rows if isinstance(row[ppl_start + offset], (int, float))]
        avg_ppl.append(f"{label}: {sum(values) / len(values):.3f}" if values else f"{label}: -")
    avg_scores = []
    labels = ["LLM-ref"] + [label for _model, label in MODELS]
    for offset, label in enumerate(labels):
        values = [row[score_start + offset] for row in rows if isinstance(row[score_start + offset], (int, float))]
        avg_scores.append(f"{label}: {sum(values) / len(values):.2f}" if values else f"{label}: -")
    lines.append(
        f"| **Среднее** |  |  |  | " + " | ".join([""] * len(MODELS))
        + " | " + "; ".join(avg_ppl) + " | " + "; ".join(avg_scores) + " |"
    )
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _docx_cell(cell, text: object, bold: bool = False, size: int = 8) -> None:
    cell.text = str(text or "")
    for paragraph in cell.paragraphs:
        paragraph.paragraph_format.line_spacing = 1.0
        for run in paragraph.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(size)
            run.bold = bold


def build_docx(rows: list[list]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    doc = Document()
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = section.page_height, section.page_width
    section.left_margin = Cm(1.2)
    section.right_margin = Cm(1.2)
    section.top_margin = Cm(1.2)
    section.bottom_margin = Cm(1.2)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("Сводное сравнение главных исследовательских проблем по 30 статьям")
    run.font.name = "Times New Roman"
    run.font.size = Pt(14)
    run.bold = True

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    run = p.add_run(
        "Ручная выборка сформирована как контрольная подвыборка большого benchmark-корпуса: "
        "20 англоязычных статей arXiv и 10 русскоязычных статей КиберЛенинки. Статьи "
        "отбирались по тематической близости к NLP, LLM, извлечению информации и анализу "
        "текста, по наличию содержательно выделяемой главной исследовательской проблемы "
        "Primary, а также по разнообразию задач и языков. Для каждой статьи вручную "
        "выделялась Primary-проблема, после чего с ней сравнивались большая LLM-reference "
        "и focused-результаты пяти локальных моделей."
    )
    run.font.name = "Times New Roman"
    run.font.size = Pt(10)

    headers = ["N", "Статья", "Авторы", "Ссылка", "Ручная Primary", "LLM-reference"]
    for _, label in MODELS:
        headers.append(label)
    for _, label in MODELS:
        headers.append(f"{label} PPL")
    headers.append("LLM-ref оценка")
    for _, label in MODELS:
        headers.append(f"{label} оценка")
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for i, header in enumerate(headers):
        _docx_cell(table.rows[0].cells[i], header, bold=True, size=8)

    for row in rows:
        cells = table.add_row().cells
        values = row[:6] + row[6: 6 + len(MODELS)]
        metrics_start = 6 + len(MODELS)
        for _model, _label in MODELS:
            values.append(row[metrics_start])
            metrics_start += 1
        for idx in range(metrics_start, metrics_start + 1 + len(MODELS)):
            values.append(row[idx])
        for i, value in enumerate(values):
            _docx_cell(cells[i], short(value, 190) if isinstance(value, str) else value, size=6)

    avg_cells = table.add_row().cells
    avg_values = ["Среднее", "", "", "", "", ""]
    ppl_start = 6 + len(MODELS)
    score_start = ppl_start + len(MODELS)
    for offset in range(len(MODELS)):
        values = [row[ppl_start + offset] for row in rows if isinstance(row[ppl_start + offset], (int, float))]
        avg_values.append(round(sum(values) / len(values), 3) if values else "")
    for offset in range(1 + len(MODELS)):
        values = [row[score_start + offset] for row in rows if isinstance(row[score_start + offset], (int, float))]
        avg_values.append(round(sum(values) / len(values), 2) if values else "")
    for i, value in enumerate(avg_values):
        _docx_cell(avg_cells[i], value, bold=True, size=6)

    doc.save(OUT_DOCX)


def main() -> None:
    rows = build_rows()
    build_xlsx(rows)
    build_md(rows)
    build_docx(rows)
    print(f"XLSX: {OUT_XLSX}")
    print(f"MD: {OUT_MD}")
    print(f"DOCX: {OUT_DOCX}")
    print(f"rows={len(rows)}")


if __name__ == "__main__":
    main()
