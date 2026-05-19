# SciExtract Experiment Reproduction Package

This repository is a clean standalone package for reproducing the SciExtract thesis experiment. It contains only the experimental code, research protocols, result tables, and the fixed corpus of 120 PDF papers.

## Repository Structure

- `research_protocols/` - thesis document, experiment protocols, validation tables, plots, machine reference annotations, and manual validation materials.
- `code/` - source code required to run the extraction pipeline, local model benchmark, validation scripts, backend API, and frontend UI.
- `corpus_papers/` - fixed experimental corpus: 100 English arXiv papers and 20 Russian CyberLeninka papers.

## Corpus

The corpus contains 120 papers:

- 100 English papers from arXiv;
- 20 Russian papers from CyberLeninka.

The initial search pool was formed from publications related to neural language models, natural language processing, information extraction, model evaluation, reasoning, and text analysis. The final corpus includes only papers with locally available PDF files, successful text extraction, and complete local model coverage for comparable experiments.

The machine experiment contains 2400 local runs:

```text
5 local models x 4 extraction strategies x 120 papers = 2400 runs
```

The manual validation subset contains 30 papers:

```text
20 English papers + 10 Russian papers
```

The subset was selected as a stratified content-control sample from the full corpus. It covers both languages, different PDF layouts, and papers where the main research problem can be checked manually.

## Local Models

The models are not included because GGUF files are large. Place compatible GGUF models into a local `models/` directory before running the full benchmark. The experiment used:

- Gemma 3 12B IT GGUF;
- Gemma 3 12B IT UD-IQ2_M GGUF;
- Qwen2.5 7B Instruct GGUF;
- DeepSeek-R1-Distill-Qwen 7B GGUF;
- Gemma 4 E4B IT GGUF.

The local inference server should expose an OpenAI-compatible API, for example through `llama-server`.

## Reproducing the Experiment

1. Install Python dependencies:

```bash
cd code
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Start a local model server. Example:

```bash
llama-server -m models/model.gguf --port 8080 --ctx-size 8192
```

3. Run the benchmark script from the package root:

```bash
PAPERS_DIR="$PWD/corpus_papers/en" MODELS_DIR="$PWD/models" RESULTS_DIR="$PWD/research_protocols/raw_results/local_benchmark" python3 code/python/scripts/benchmark.py --help
```

4. Rebuild summaries and statistics:

```bash
RESULTS_DIR="$PWD/research_protocols/raw_results/local_benchmark" DATA_RU_DIR="$PWD/corpus_papers/ru" python3 code/python/scripts/rebuild_benchmark_summaries.py

CORPUS_PATH="$PWD/corpus_papers/corpus_registry.json" BENCHMARK_DIR="$PWD/research_protocols/raw_results/local_benchmark" COMPARISONS_DIR="$PWD/research_protocols/machine_reference/comparisons" OUT_JSON="$PWD/research_protocols/statistics/statistical_summary.json" OUT_MD="$PWD/research_protocols/statistics/statistical_summary.md" python3 code/python/scripts/statistical_summary.py
```

5. Review ready-made protocols and tables in `research_protocols/`.

## Product Code

The product implementation is included in `code/backend` and `code/frontend`.

Backend:

```bash
cd code/backend
make test
make dev
```

Frontend:

```bash
cd code/frontend
npm install
npm run dev
```

## Notes

This package intentionally excludes thesis drafts, unrelated research notes, old examples, IDE files, caches, local virtual environments, downloaded dependencies, and local model weights.
