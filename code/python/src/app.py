"""Gradio web interface for the research problem extractor."""

import json
import logging
import tempfile
from pathlib import Path

import gradio as gr

from .config import Config
from .pipeline import process_paper

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def extract_from_pdf(
    pdf_file,
    server_url: str,
    temperature: float,
    use_verification: bool,
    prompt_strategy: str,
) -> tuple[str, str, str]:
    """Process uploaded PDF and return results.

    Returns:
        Tuple of (problems_text, json_output, status_message)
    """
    if pdf_file is None:
        return "", "", "Загрузите PDF-файл"

    config = Config(
        server_url=server_url,
        temperature=temperature,
        use_verification=use_verification,
        prompt_strategy=prompt_strategy,
    )

    try:
        result = process_paper(pdf_file.name, config)
    except ConnectionError:
        return "", "", (
            f"Не удалось подключиться к LLM-серверу ({server_url}). "
            "Убедитесь, что llama-server запущен."
        )
    except Exception as e:
        return "", "", f"Ошибка: {e}"

    # Format problems as readable text
    problems = result["problems"]
    if not problems:
        problems_text = "Научные проблемы не обнаружены."
    else:
        lines = []
        for p in problems:
            type_label = {"primary": "Основная", "secondary": "Вторичная", "background": "Фоновая"}
            lines.append(
                f"### {p['id']}. [{type_label.get(p['type'], p['type'])}] "
                f"(уверенность: {p['confidence']})\n\n"
                f"**Проблема:** {p['problem']}\n\n"
                f"**Цитата:** _{p.get('evidence', 'N/A')}_\n\n"
                f"**Секция:** {p.get('section', 'N/A')}\n\n---\n"
            )
        problems_text = "\n".join(lines)

    json_output = json.dumps(result, ensure_ascii=False, indent=2)
    meta = result["metadata"]
    status = (
        f"Обработано за {meta['processing_time_sec']:.1f} сек. | "
        f"Извлечено проблем: {len(problems)} | "
        f"Чанков: {meta['chunks_processed']} | "
        f"Модель: {meta['model']}"
    )

    return problems_text, json_output, status


def create_app() -> gr.Blocks:
    """Create the Gradio application."""

    with gr.Blocks(
        title="Research Problem Extractor",
        theme=gr.themes.Soft(),
    ) as app:
        gr.Markdown(
            "# Извлечение научных проблем из академических публикаций\n"
            "Загрузите PDF научной статьи — инструмент извлечёт "
            "исследовательские проблемы с помощью локальной LLM (Gemma 3 12B)."
        )

        with gr.Row():
            with gr.Column(scale=1):
                pdf_input = gr.File(
                    label="PDF-файл публикации",
                    file_types=[".pdf"],
                    type="filepath",
                )

                with gr.Accordion("Настройки", open=False):
                    server_url = gr.Textbox(
                        label="URL LLM-сервера",
                        value="http://localhost:8080",
                    )
                    temperature = gr.Slider(
                        label="Temperature",
                        minimum=0.0,
                        maximum=1.0,
                        value=0.1,
                        step=0.05,
                    )
                    prompt_strategy = gr.Radio(
                        label="Стратегия извлечения",
                        choices=[
                            ("Только главная проблема", "focused"),
                            ("Главная + подпроблемы (до 3)", "balanced"),
                            ("Все проблемы", "exhaustive"),
                        ],
                        value="focused",
                    )
                    use_verification = gr.Checkbox(
                        label="Верификационный проход",
                        value=True,
                    )

                extract_btn = gr.Button(
                    "Извлечь проблемы",
                    variant="primary",
                    size="lg",
                )
                status_box = gr.Textbox(label="Статус", interactive=False)

            with gr.Column(scale=2):
                with gr.Tabs():
                    with gr.TabItem("Результаты"):
                        problems_output = gr.Markdown(
                            label="Извлечённые проблемы",
                        )
                    with gr.TabItem("JSON"):
                        json_output = gr.Code(
                            label="JSON-вывод",
                            language="json",
                        )

        extract_btn.click(
            fn=extract_from_pdf,
            inputs=[pdf_input, server_url, temperature, use_verification, prompt_strategy],
            outputs=[problems_output, json_output, status_box],
        )

        gr.Markdown(
            "---\n"
            "*Инструмент разработан в рамках ВКРБ, каф. 304 МАИ (НИУ), 2026*"
        )

    return app


if __name__ == "__main__":
    app = create_app()
    app.launch(server_name="0.0.0.0", server_port=7860)
