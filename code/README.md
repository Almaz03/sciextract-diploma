# Code

This directory contains the source code needed to inspect or rerun the experiment.

- `python/` - PDF parsing, extraction pipeline, benchmark scripts, validation scripts, and report generation helpers.
- `backend/` - Go API implementation of the SciExtract product.
- `frontend/` - React + TypeScript user interface.

Model weights are intentionally excluded. Put GGUF files into a local `models/` directory when rerunning the full local-model benchmark.
