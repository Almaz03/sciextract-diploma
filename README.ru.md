# Пакет воспроизведения эксперимента SciExtract

Этот репозиторий является отдельной чистой версией материалов эксперимента по ВКР. Здесь нет черновиков, примеров чужих ВКР, рабочих заметок и лишних исследований. В репозиторий включены только код, протоколы, таблицы результатов и зафиксированный корпус из 120 PDF-статей.

## Структура

- `research_protocols/` - основной документ ВКР, протоколы исследования, таблицы ручной проверки, статистика, графики, машинная референсная разметка и материалы ручной валидации.
- `code/` - код для запуска извлечения, локального эксперимента, пересчёта метрик, backend API и frontend UI.
- `corpus_papers/` - корпус статей: 100 англоязычных PDF из arXiv и 20 русскоязычных PDF из КиберЛенинки.

## Корпус

В корпус включено 120 публикаций:

- 100 англоязычных статей arXiv;
- 20 русскоязычных статей КиберЛенинки.

Первичный поиск выполнялся по публикациям, связанным с нейросетевыми языковыми моделями, обработкой естественного языка, извлечением информации, оценкой моделей, рассуждением и анализом текста. В итоговый корпус попали только статьи, для которых был доступен PDF, текст корректно извлекался конвейером и были получены сопоставимые результаты всех локальных моделей.

Массовый эксперимент содержит 2400 локальных запусков:

```text
5 локальных моделей x 4 стратегии извлечения x 120 статей = 2400 запусков
```

Ручная проверка выполнена на 30 статьях:

```text
20 англоязычных статей + 10 русскоязычных статей
```

Эта подвыборка является содержательным контролем из полного корпуса. Она покрывает оба языка, разные типы PDF-вёрстки и статьи, где можно вручную проверить главную исследовательскую проблему.

## Локальные модели

Файлы моделей не включены в репозиторий из-за размера. Для полного запуска эксперимента нужно локально положить GGUF-модели в папку `models/` и запустить OpenAI-совместимый сервер, например `llama-server`.

В эксперименте использовались:

- Gemma 3 12B IT GGUF;
- Gemma 3 12B IT UD-IQ2_M GGUF;
- Qwen2.5 7B Instruct GGUF;
- DeepSeek-R1-Distill-Qwen 7B GGUF;
- Gemma 4 E4B IT GGUF.

## Как воспроизвести

1. Установить Python-зависимости:

```bash
cd code
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Запустить локальный сервер модели:

```bash
llama-server -m models/model.gguf --port 8080 --ctx-size 8192
```

3. Запустить скрипт эксперимента:

```bash
PAPERS_DIR="$PWD/corpus_papers/en" MODELS_DIR="$PWD/models" RESULTS_DIR="$PWD/research_protocols/raw_results/local_benchmark" python3 code/python/scripts/benchmark.py --help
```

4. Пересобрать сводные таблицы и статистику:

```bash
RESULTS_DIR="$PWD/research_protocols/raw_results/local_benchmark" DATA_RU_DIR="$PWD/corpus_papers/ru" python3 code/python/scripts/rebuild_benchmark_summaries.py

CORPUS_PATH="$PWD/corpus_papers/corpus_registry.json" BENCHMARK_DIR="$PWD/research_protocols/raw_results/local_benchmark" COMPARISONS_DIR="$PWD/research_protocols/machine_reference/comparisons" OUT_JSON="$PWD/research_protocols/statistics/statistical_summary.json" OUT_MD="$PWD/research_protocols/statistics/statistical_summary.md" python3 code/python/scripts/statistical_summary.py
```

5. Готовые документы, таблицы и графики находятся в `research_protocols/`.

## Код продукта

Backend находится в `code/backend`:

```bash
cd code/backend
make test
make dev
```

Frontend находится в `code/frontend`:

```bash
cd code/frontend
npm install
npm run dev
```

## Что специально исключено

В пакет не включены черновики диплома, папка `samples`, личные исследовательские заметки, IDE-файлы, кэши, виртуальные окружения, скачанные зависимости и веса локальных моделей.
