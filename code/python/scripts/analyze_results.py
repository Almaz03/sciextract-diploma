#!/usr/bin/env python3
"""Analyze benchmark results: models × prompt strategies.

Reads results from:
    results/benchmark/{model}/{strategy}/{paper}.json
    results/benchmark/summary.json

Generates:
    - Console summary table (model × strategy)
    - Bar charts: metrics per model, grouped by strategy
    - Scatter: quality vs model size
    - Box plot: perplexity distribution
    - Heatmap: time per paper × model (for each strategy)
    - LaTeX table for thesis

Usage:
    python scripts/analyze_results.py              # Full analysis
    python scripts/analyze_results.py --no-plots   # Table only
"""

import argparse
import json
import logging
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "results" / "benchmark"
MODELS_DIR = ROOT / "models"
PLOTS_DIR = RESULTS_DIR / "plots"

STRATEGY_ORDER = ["focused", "balanced", "exhaustive", "markers"]
COLORS_STRATEGY = ["#1976D2", "#F57C00", "#388E3C", "#7B1FA2"]
_PALETTE = ["#2196F3", "#FF9800", "#4CAF50", "#F44336", "#9C27B0", "#00BCD4", "#FF5722", "#607D8B"]

# --- Short display names for print-quality charts ---
SHORT_NAMES: dict[str, str] = {
    "gemma-3-12b-it-iq2xs_v2": "Gemma3 IQ2_XS",
    "gemma-3-12b-it-UD-IQ2_M": "Gemma3 UD",
    "Qwen2.5-7B-Instruct-IQ2_M": "Qwen 7B",
    "DeepSeek-R1-Distill-Qwen-7B-IQ2_M": "DeepSeek R1",
    "gemma-4-E4B-it-UD-IQ2_M": "Gemma4 E4B",
}

# Fixed color per model (for consistency across all charts)
MODEL_COLORS: dict[str, str] = {
    "gemma-3-12b-it-iq2xs_v2": "#2196F3",
    "gemma-3-12b-it-UD-IQ2_M": "#4CAF50",
    "Qwen2.5-7B-Instruct-IQ2_M": "#FF9800",
    "DeepSeek-R1-Distill-Qwen-7B-IQ2_M": "#F44336",
    "gemma-4-E4B-it-UD-IQ2_M": "#9C27B0",
}

# Default figure params for thesis-quality output
DPI = 200
FONT_AXIS = 11
FONT_TITLE = 13
FONT_TICK = 10

# Expected problem counts per strategy
EXPECTED_COUNTS = {"focused": 1, "balanced": 3, "exhaustive": None, "markers": 1}


def _short(name: str) -> str:
    """Get short display name for a model."""
    return SHORT_NAMES.get(name, name[:20])


def _mcolor(name: str) -> str:
    """Get fixed color for a model."""
    return MODEL_COLORS.get(name, "#607D8B")


# --- Dynamic model discovery ---

def _get_model_size_gb(model_name: str) -> float | None:
    """Get model file size in GB from disk."""
    gguf = MODELS_DIR / f"{model_name}.gguf"
    if gguf.exists():
        return round(gguf.stat().st_size / (1024 ** 3), 1)
    return None


def _discover_models(summary: list[dict]) -> list[str]:
    """Discover model order from summary data (preserves insertion order)."""
    seen: dict[str, None] = {}
    for r in summary:
        m = r.get("model")
        if m and m not in seen:
            seen[m] = None
    return list(seen.keys())


def _discover_strategies(summary: list[dict]) -> list[str]:
    """Discover strategies from summary data, sorted by STRATEGY_ORDER."""
    found = {r.get("strategy") for r in summary if r.get("strategy")}
    ordered = [s for s in STRATEGY_ORDER if s in found]
    # Append any unknown strategies
    for s in sorted(found):
        if s not in ordered:
            ordered.append(s)
    return ordered


def _model_color(idx: int) -> str:
    return _PALETTE[idx % len(_PALETTE)]


def _strategy_color(strategy: str) -> str:
    if strategy in STRATEGY_ORDER:
        return COLORS_STRATEGY[STRATEGY_ORDER.index(strategy) % len(COLORS_STRATEGY)]
    return "#757575"


# --- Data loading ---

def load_summary() -> list[dict]:
    """Load summary.json."""
    path = RESULTS_DIR / "summary.json"
    if not path.exists():
        raise FileNotFoundError(f"No summary at {path}. Run benchmark.py first.")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_per_paper_metrics() -> dict[str, dict[str, list[dict]]]:
    """Load individual paper results.

    Returns:
        {model: {strategy: [{paper, metrics, time}, ...]}}
    """
    data: dict[str, dict[str, list[dict]]] = {}
    for model_dir in sorted(RESULTS_DIR.iterdir()):
        if not model_dir.is_dir() or model_dir.name in ("plots",):
            continue
        model = model_dir.name
        data[model] = {}
        for strat_dir in sorted(model_dir.iterdir()):
            if not strat_dir.is_dir():
                continue
            strategy = strat_dir.name
            entries = []
            for f in sorted(strat_dir.glob("*.json")):
                try:
                    with open(f, encoding="utf-8") as fh:
                        result = json.load(fh)
                    entries.append({
                        "paper": f.stem,
                        "metrics": result.get("metrics", {}),
                        "time": result.get("metadata", {}).get("processing_time_sec"),
                    })
                except Exception:
                    continue
            if entries:
                data[model][strategy] = entries
    return data


def sort_summary(summary: list[dict]) -> list[dict]:
    """Sort by model order (discovery), then strategy order."""
    models = _discover_models(summary)
    strategies = _discover_strategies(summary)
    m_order = {n: i for i, n in enumerate(models)}
    s_order = {n: i for i, n in enumerate(strategies)}
    return sorted(summary, key=lambda r: (
        m_order.get(r.get("model", ""), 99),
        s_order.get(r.get("strategy", ""), 99),
    ))


# --- Console output ---

def print_summary_table(summary: list[dict]) -> None:
    """Print formatted comparison table."""
    summary = sort_summary(summary)

    W = 45
    total_w = W + 60
    print("\n" + "=" * total_w)
    print("BENCHMARK RESULTS — Model × Prompt Strategy")
    print("=" * total_w)
    header = (
        f"{'Model':<{W}} {'Strategy':<12} {'Size':>6} {'PPL':>8} {'Sim':>8} "
        f"{'Probs':>7} {'Time':>8} {'N':>5}"
    )
    print(header)
    print("-" * total_w)

    prev_model = None
    for r in summary:
        model = r.get("model", "?")
        strategy = r.get("strategy", "?")
        size = _get_model_size_gb(model)
        ppl = r.get("avg_perplexity")
        sim = r.get("avg_context_similarity")
        probs = r.get("avg_problem_count")
        time_s = r.get("avg_time_sec")
        papers = r.get("processed", "?")

        if prev_model and model != prev_model:
            print("-" * total_w)
        prev_model = model

        size_str = f"{size}G" if size is not None else "?"
        print(
            f"{model:<{W}} {strategy:<12} {size_str:>6} "
            f"{f'{ppl:.2f}' if ppl is not None else '-':>8} "
            f"{f'{sim:.3f}' if sim is not None else '-':>8} "
            f"{f'{probs:.1f}' if probs is not None else '-':>7} "
            f"{f'{time_s:.1f}s' if time_s is not None else '-':>8} "
            f"{papers:>5}"
        )
    print("=" * total_w)


# --- Plots ---

def plot_metrics_by_model_and_strategy(summary: list[dict]) -> None:
    """Grouped bar chart: metrics per model, bars colored by strategy."""
    summary = sort_summary(summary)
    models_present = _discover_models(summary)
    strategies_present = _discover_strategies(summary)

    lookup = {}
    for r in summary:
        lookup[(r.get("model"), r.get("strategy"))] = r

    metrics_config = [
        ("avg_perplexity", "Perplexity (lower is better)"),
        ("avg_context_similarity", "Context Similarity (higher is better)"),
        ("avg_problem_count", "Problem Count"),
        ("avg_time_sec", "Avg Time (s)"),
    ]

    fig, axes = plt.subplots(2, 2, figsize=(16, 10))
    axes = axes.flatten()

    n_models = len(models_present)
    n_strats = len(strategies_present)
    bar_width = 0.8 / max(n_strats, 1)
    x = np.arange(n_models)

    for ax, (key, title) in zip(axes, metrics_config):
        for j, strat in enumerate(strategies_present):
            values = []
            for model in models_present:
                r = lookup.get((model, strat), {})
                values.append(r.get(key, 0) or 0)
            offset = (j - n_strats / 2 + 0.5) * bar_width
            bars = ax.bar(x + offset, values, bar_width * 0.9,
                          label=strat, color=_strategy_color(strat),
                          edgecolor="white", linewidth=0.5)
            for bar, val in zip(bars, values):
                if val:
                    ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                            f"{val:.2f}", ha="center", va="bottom", fontsize=6)

        ax.set_title(title, fontsize=11, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(models_present, fontsize=7, rotation=20, ha="right")
        ax.legend(fontsize=8)
        ax.grid(axis="y", alpha=0.3)

    plt.suptitle("Model × Strategy Comparison", fontsize=14, fontweight="bold")
    plt.tight_layout(rect=[0, 0, 1, 0.96])
    path = PLOTS_DIR / "metrics_model_strategy.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


def plot_quality_vs_size(summary: list[dict]) -> None:
    """Scatter: similarity vs model size, markers per strategy."""
    fig, ax = plt.subplots(figsize=(10, 6))
    marker_shapes = {"focused": "o", "balanced": "s", "exhaustive": "D", "markers": "^"}
    models_present = _discover_models(summary)

    for r in summary:
        model = r.get("model", "?")
        strategy = r.get("strategy", "?")
        size = _get_model_size_gb(model)
        sim = r.get("avg_context_similarity")
        if sim is None or size is None:
            continue

        mi = models_present.index(model) if model in models_present else 0
        ax.scatter(size, sim, s=120,
                   c=_model_color(mi),
                   marker=marker_shapes.get(strategy, "o"),
                   edgecolors="black", linewidth=0.5, zorder=5)
        ax.annotate(f"{model[:20]}\n{strategy}", (size, sim),
                    textcoords="offset points", xytext=(6, 6), fontsize=6)

    ax.set_xlabel("Model Size (GB)", fontsize=12)
    ax.set_ylabel("Context Similarity", fontsize=12)
    ax.set_title("Quality vs Model Size by Strategy", fontsize=13, fontweight="bold")
    ax.grid(True, alpha=0.3)

    from matplotlib.lines import Line2D
    legend_elements = []
    for s, m in marker_shapes.items():
        legend_elements.append(Line2D([0], [0], marker=m, color="gray", label=s,
                                       markersize=8, linestyle="None"))
    ax.legend(handles=legend_elements, title="Strategy", loc="lower right")

    plt.tight_layout()
    path = PLOTS_DIR / "quality_vs_size.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


def plot_perplexity_boxplot(per_paper: dict[str, dict[str, list[dict]]]) -> None:
    """Box plot: perplexity distribution, grouped by model, colored by strategy."""
    fig, ax = plt.subplots(figsize=(14, 6))
    models = list(per_paper.keys())
    strategies = _discover_strategies([
        {"strategy": s} for m in per_paper.values() for s in m.keys()
    ])

    data = []
    labels = []
    colors = []

    for model in models:
        for strategy in strategies:
            if strategy not in per_paper.get(model, {}):
                continue
            ppl_values = [
                e["metrics"]["perplexity"]
                for e in per_paper[model][strategy]
                if e["metrics"].get("perplexity") is not None
            ]
            if ppl_values:
                data.append(ppl_values)
                short = model[:25]
                labels.append(f"{short}\n{strategy}")
                colors.append(_strategy_color(strategy))

    if not data:
        logger.warning("No perplexity data for box plot")
        return

    bp = ax.boxplot(data, tick_labels=labels, patch_artist=True, showmeans=True,
                    meanprops=dict(marker="D", markerfacecolor="red", markersize=5))

    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.4)

    ax.set_ylabel("Perplexity", fontsize=12)
    ax.set_title("Perplexity Distribution: Model × Strategy", fontsize=13, fontweight="bold")
    ax.tick_params(axis="x", rotation=45, labelsize=7)
    ax.grid(True, axis="y", alpha=0.3)

    plt.tight_layout()
    path = PLOTS_DIR / "perplexity_boxplot.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


def plot_time_heatmap(per_paper: dict[str, dict[str, list[dict]]], strategy: str = "focused") -> None:
    """Heatmap: processing time per paper × model for a given strategy."""
    models_present = [m for m in per_paper if strategy in per_paper[m]]
    all_papers: set[str] = set()
    for model in models_present:
        for e in per_paper[model][strategy]:
            all_papers.add(e["paper"])

    papers = sorted(all_papers)[:30]

    if not models_present or not papers:
        logger.warning(f"Insufficient data for heatmap (strategy={strategy})")
        return

    matrix = np.full((len(models_present), len(papers)), np.nan)
    for i, model in enumerate(models_present):
        paper_time = {e["paper"]: e["time"] for e in per_paper[model][strategy] if e["time"] is not None}
        for j, paper in enumerate(papers):
            if paper in paper_time:
                matrix[i, j] = paper_time[paper]

    fig, ax = plt.subplots(figsize=(max(12, len(papers) * 0.4), max(3, len(models_present) * 0.8)))
    im = ax.imshow(matrix, aspect="auto", cmap="YlOrRd")
    ax.set_yticks(range(len(models_present)))
    ax.set_yticklabels([m[:30] for m in models_present], fontsize=8)
    ax.set_xticks(range(len(papers)))
    ax.set_xticklabels([p[:15] for p in papers], rotation=90, fontsize=6)
    ax.set_title(f"Processing Time (s) — strategy: {strategy}", fontsize=13, fontweight="bold")
    fig.colorbar(im, ax=ax, label="Time (s)", shrink=0.8)

    plt.tight_layout()
    path = PLOTS_DIR / f"time_heatmap_{strategy}.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


# --- Advanced plots (8 new) ---


def plot_radar_models(summary: list[dict]) -> None:
    """Radar diagram: 5 models on focused strategy, 5 normalised axes."""
    from matplotlib.patches import FancyBboxPatch

    strat = "focused"
    rows = [r for r in summary if r.get("strategy") == strat]
    if not rows:
        logger.warning("No focused data for radar")
        return

    axes_labels = ["1/PPL", "CtxSim", "Confidence", "CountCompl", "1/Time"]
    n_axes = len(axes_labels)

    # Collect raw values
    raw: dict[str, list[float]] = {}
    for r in rows:
        model = r["model"]
        ppl = r.get("avg_perplexity", 1)
        sim = r.get("avg_context_similarity", 0)
        conf = r.get("avg_avg_confidence", 0)
        cnt = r.get("avg_problem_count", 0)
        time_s = r.get("avg_time_sec", 1)
        raw[model] = [1.0 / max(ppl, 0.01), sim, conf,
                       1.0 / (1.0 + abs(1.0 - cnt)), 1.0 / max(time_s, 0.01)]

    # Min-max normalise each axis across models
    all_vals = np.array(list(raw.values()))
    mins = all_vals.min(axis=0)
    maxs = all_vals.max(axis=0)
    ranges = maxs - mins
    ranges[ranges == 0] = 1.0

    normed: dict[str, list[float]] = {}
    for model, vals in raw.items():
        normed[model] = list((np.array(vals) - mins) / ranges)

    angles = np.linspace(0, 2 * np.pi, n_axes, endpoint=False).tolist()
    angles += angles[:1]

    fig, ax = plt.subplots(figsize=(8, 8), subplot_kw=dict(polar=True))
    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(axes_labels, fontsize=FONT_TICK)
    ax.set_ylim(0, 1.05)

    for model, vals in normed.items():
        values = vals + vals[:1]
        ax.plot(angles, values, linewidth=2, label=_short(model), color=_mcolor(model))
        ax.fill(angles, values, alpha=0.08, color=_mcolor(model))

    ax.legend(loc="upper right", bbox_to_anchor=(1.3, 1.1), fontsize=9)
    ax.set_title("Model Comparison (focused strategy)", fontsize=FONT_TITLE,
                 fontweight="bold", pad=20)

    path = PLOTS_DIR / "radar_models_focused.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


def plot_quantization_delta(summary: list[dict]) -> None:
    """Horizontal bars: delta IQ2_XS vs UD-IQ2_M across 4 strategies."""
    iq2 = "gemma-3-12b-it-iq2xs_v2"
    ud = "gemma-3-12b-it-UD-IQ2_M"
    lookup = {(r["model"], r["strategy"]): r for r in summary}

    strategies = _discover_strategies(summary)
    metrics = [
        ("avg_perplexity", "PPL", -1),        # lower is better → negative delta = UD better
        ("avg_context_similarity", "CtxSim", 1),
        ("avg_avg_confidence", "Confidence", 1),
    ]

    fig, axes = plt.subplots(1, len(metrics), figsize=(15, 5), sharey=True)

    y_pos = np.arange(len(strategies))
    for ax, (key, label, sign) in zip(axes, metrics):
        deltas = []
        for strat in strategies:
            r_ud = lookup.get((ud, strat), {})
            r_iq = lookup.get((iq2, strat), {})
            v_ud = r_ud.get(key, 0) or 0
            v_iq = r_iq.get(key, 0) or 0
            deltas.append(v_ud - v_iq)

        colors = ["#4CAF50" if (d * sign > 0) else "#F44336" for d in deltas]
        ax.barh(y_pos, deltas, color=colors, edgecolor="white", height=0.6)
        ax.set_yticks(y_pos)
        ax.set_yticklabels(strategies, fontsize=FONT_TICK)
        ax.set_xlabel(f"\u0394 {label} (UD \u2212 IQ2_XS)", fontsize=FONT_AXIS)
        ax.axvline(0, color="black", linewidth=0.8)
        ax.grid(axis="x", alpha=0.3)
        ax.set_title(label, fontsize=FONT_TITLE, fontweight="bold")

        for i, d in enumerate(deltas):
            ax.text(d + (0.001 if d >= 0 else -0.001), i, f"{d:+.4f}",
                    va="center", ha="left" if d >= 0 else "right", fontsize=9)

    fig.suptitle("Quantization Impact: UD-IQ2_M vs IQ2_XS (Experiment 3)",
                 fontsize=FONT_TITLE + 1, fontweight="bold")
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    path = PLOTS_DIR / "quantization_delta.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


def plot_gemma3_vs_gemma4(summary: list[dict]) -> None:
    """Paired comparison: Gemma 3 UD vs Gemma 4 E4B by strategy."""
    g3 = "gemma-3-12b-it-UD-IQ2_M"
    g4 = "gemma-4-E4B-it-UD-IQ2_M"
    lookup = {(r["model"], r["strategy"]): r for r in summary}
    strategies = _discover_strategies(summary)

    metrics = [
        ("avg_perplexity", "Perplexity (lower is better)"),
        ("avg_context_similarity", "Context Similarity"),
        ("avg_avg_confidence", "Confidence"),
    ]

    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    x = np.arange(len(strategies))
    w = 0.35

    for ax, (key, title) in zip(axes, metrics):
        vals_g3 = [lookup.get((g3, s), {}).get(key, 0) or 0 for s in strategies]
        vals_g4 = [lookup.get((g4, s), {}).get(key, 0) or 0 for s in strategies]

        bars1 = ax.bar(x - w / 2, vals_g3, w, label="Gemma3 UD", color=_mcolor(g3),
                        edgecolor="white")
        bars2 = ax.bar(x + w / 2, vals_g4, w, label="Gemma4 E4B", color=_mcolor(g4),
                        edgecolor="white")

        for bars in (bars1, bars2):
            for bar in bars:
                h = bar.get_height()
                ax.text(bar.get_x() + bar.get_width() / 2, h, f"{h:.3f}",
                        ha="center", va="bottom", fontsize=8)

        ax.set_xticks(x)
        ax.set_xticklabels(strategies, fontsize=FONT_TICK)
        ax.set_title(title, fontsize=FONT_TITLE, fontweight="bold")
        ax.legend(fontsize=9)
        ax.grid(axis="y", alpha=0.3)

    fig.suptitle("Gemma 3 vs Gemma 4 (Experiment 4)", fontsize=FONT_TITLE + 1,
                 fontweight="bold")
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    path = PLOTS_DIR / "gemma3_vs_gemma4.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


def plot_strategy_trends(summary: list[dict]) -> None:
    """Line chart: metric trends across strategies, one line per model."""
    models = _discover_models(summary)
    strategies = _discover_strategies(summary)
    lookup = {(r["model"], r["strategy"]): r for r in summary}

    metrics = [
        ("avg_perplexity", "Perplexity"),
        ("avg_context_similarity", "Context Similarity"),
        ("avg_avg_confidence", "Confidence"),
    ]

    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    x = np.arange(len(strategies))

    for ax, (key, title) in zip(axes, metrics):
        for model in models:
            vals = [lookup.get((model, s), {}).get(key, None) for s in strategies]
            # Skip if all None
            if all(v is None for v in vals):
                continue
            vals = [v if v is not None else np.nan for v in vals]
            ax.plot(x, vals, marker="o", linewidth=2, markersize=6,
                    label=_short(model), color=_mcolor(model))

        ax.set_xticks(x)
        ax.set_xticklabels(strategies, fontsize=FONT_TICK)
        ax.set_ylabel(title, fontsize=FONT_AXIS)
        ax.set_title(title, fontsize=FONT_TITLE, fontweight="bold")
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    fig.suptitle("Metric Trends across Prompt Strategies", fontsize=FONT_TITLE + 1,
                 fontweight="bold")
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    path = PLOTS_DIR / "strategy_trends.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


def plot_confidence_similarity_violin(per_paper: dict[str, dict[str, list[dict]]]) -> None:
    """Violin plots: confidence and similarity distributions (focused strategy)."""
    strat = "focused"
    models = [m for m in per_paper if strat in per_paper[m]]
    if not models:
        logger.warning("No focused data for violin plot")
        return

    fig, axes = plt.subplots(1, 2, figsize=(14, 6))

    for ax, (metric_key, title) in zip(axes, [
        ("avg_confidence", "Confidence"),
        ("context_similarity", "Context Similarity"),
    ]):
        data_list = []
        labels = []
        colors = []
        for model in models:
            vals = [
                e["metrics"][metric_key]
                for e in per_paper[model][strat]
                if e["metrics"].get(metric_key) is not None
            ]
            if vals:
                data_list.append(vals)
                labels.append(_short(model))
                colors.append(_mcolor(model))

        if not data_list:
            continue

        parts = ax.violinplot(data_list, positions=range(len(data_list)),
                              showmeans=True, showmedians=True)

        for i, pc in enumerate(parts["bodies"]):
            pc.set_facecolor(colors[i])
            pc.set_alpha(0.5)
        for partname in ("cmeans", "cmedians", "cbars", "cmins", "cmaxes"):
            if partname in parts:
                parts[partname].set_color("black")

        ax.set_xticks(range(len(labels)))
        ax.set_xticklabels(labels, fontsize=FONT_TICK, rotation=15, ha="right")
        ax.set_ylabel(title, fontsize=FONT_AXIS)
        ax.set_title(f"{title} Distribution (focused)", fontsize=FONT_TITLE, fontweight="bold")
        ax.grid(axis="y", alpha=0.3)

    plt.tight_layout()
    path = PLOTS_DIR / "confidence_similarity_violin.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


def plot_pareto_speed_quality(summary: list[dict]) -> None:
    """Pareto front: speed vs composite quality score."""
    models = _discover_models(summary)
    strategies = _discover_strategies(summary)

    # Compute normalisation bounds from summary
    all_sim = [r["avg_context_similarity"] for r in summary if r.get("avg_context_similarity")]
    all_conf = [r["avg_avg_confidence"] for r in summary if r.get("avg_avg_confidence")]
    all_ppl = [r["avg_perplexity"] for r in summary if r.get("avg_perplexity")]

    def _norm(v, lo, hi):
        return (v - lo) / (hi - lo) if hi > lo else 0.5

    sim_lo, sim_hi = min(all_sim), max(all_sim)
    conf_lo, conf_hi = min(all_conf), max(all_conf)
    ppl_lo, ppl_hi = min(all_ppl), max(all_ppl)

    points = []  # (time, score, model, strategy)
    for r in summary:
        t = r.get("avg_time_sec")
        sim = r.get("avg_context_similarity")
        conf = r.get("avg_avg_confidence")
        ppl = r.get("avg_perplexity")
        if None in (t, sim, conf, ppl):
            continue
        # Composite: 0.4*Sim + 0.4*Conf + 0.2*(1/PPL normalised)
        inv_ppl_norm = _norm(1.0 / ppl, 1.0 / ppl_hi, 1.0 / ppl_lo)
        score = 0.4 * _norm(sim, sim_lo, sim_hi) + 0.4 * _norm(conf, conf_lo, conf_hi) + 0.2 * inv_ppl_norm
        points.append((t, score, r["model"], r["strategy"]))

    if not points:
        logger.warning("No data for Pareto plot")
        return

    # Pareto front (minimise time, maximise score)
    pts_sorted = sorted(points, key=lambda p: p[0])
    pareto = []
    best_score = -1
    for p in pts_sorted:
        if p[1] > best_score:
            pareto.append(p)
            best_score = p[1]

    fig, ax = plt.subplots(figsize=(12, 7))

    for t, score, model, strat in points:
        ax.scatter(t, score, s=100, c=_mcolor(model),
                   marker={"focused": "o", "balanced": "s", "exhaustive": "D", "markers": "^"}.get(strat, "o"),
                   edgecolors="black", linewidth=0.5, zorder=5)
        ax.annotate(f"{_short(model)}\n{strat}", (t, score),
                    textcoords="offset points", xytext=(6, 6), fontsize=7)

    # Pareto front line
    if len(pareto) >= 2:
        pareto_t = [p[0] for p in pareto]
        pareto_s = [p[1] for p in pareto]
        ax.plot(pareto_t, pareto_s, "k--", linewidth=1.5, alpha=0.6, label="Pareto front")

    ax.set_xlabel("Average Time per Paper (s)", fontsize=FONT_AXIS)
    ax.set_ylabel("Composite Quality Score", fontsize=FONT_AXIS)
    ax.set_title("Speed vs Quality: Pareto Front", fontsize=FONT_TITLE, fontweight="bold")
    ax.legend(fontsize=9)
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    path = PLOTS_DIR / "pareto_speed_quality.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


def plot_problem_count_compliance(summary: list[dict]) -> None:
    """Grouped bar: actual vs expected problem count per model×strategy."""
    models = _discover_models(summary)
    strategies = _discover_strategies(summary)
    lookup = {(r["model"], r["strategy"]): r for r in summary}

    fig, ax = plt.subplots(figsize=(14, 6))
    n_models = len(models)
    n_strats = len(strategies)
    bar_width = 0.8 / max(n_strats, 1)
    x = np.arange(n_models)

    for j, strat in enumerate(strategies):
        vals = []
        for model in models:
            r = lookup.get((model, strat), {})
            vals.append(r.get("avg_problem_count", 0) or 0)
        offset = (j - n_strats / 2 + 0.5) * bar_width
        bars = ax.bar(x + offset, vals, bar_width * 0.9, label=strat,
                      color=_strategy_color(strat), edgecolor="white", linewidth=0.5)
        for bar, val in zip(bars, vals):
            if val:
                ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                        f"{val:.1f}", ha="center", va="bottom", fontsize=8)

    # Expected count lines
    # Show expected counts as horizontal spans
    xmin, xmax = -0.5, n_models - 0.5
    for strat, expected in EXPECTED_COUNTS.items():
        if expected is not None:
            color = _strategy_color(strat)
            ax.hlines(expected, xmin, xmax, linestyles="dashed", colors=color,
                      linewidth=1.2, alpha=0.6)
            ax.text(xmax + 0.05, expected, f"expected ({strat}): {expected}",
                    fontsize=8, va="center", color=color, alpha=0.8)

    ax.set_xticks(x)
    ax.set_xticklabels([_short(m) for m in models], fontsize=FONT_TICK)
    ax.set_ylabel("Average Problem Count", fontsize=FONT_AXIS)
    ax.set_title("Problem Count Compliance by Model and Strategy",
                 fontsize=FONT_TITLE, fontweight="bold")
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)

    plt.tight_layout()
    path = PLOTS_DIR / "problem_count_compliance.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


def plot_metrics_correlation(per_paper: dict[str, dict[str, list[dict]]]) -> None:
    """Correlation heatmap: Pearson r between all per-paper metrics."""
    # Collect all per-paper data points
    metric_keys = ["perplexity", "context_similarity", "avg_confidence", "problem_count"]
    display_names = ["PPL", "CtxSim", "Confidence", "Count"]

    # Also include time
    all_data: dict[str, list[float]] = {k: [] for k in metric_keys}
    all_data["time"] = []
    display_names.append("Time")

    for model in per_paper:
        for strat in per_paper[model]:
            for entry in per_paper[model][strat]:
                m = entry["metrics"]
                t = entry.get("time")
                # Only include rows where all values present
                if any(m.get(k) is None for k in metric_keys):
                    continue
                if t is None:
                    continue
                for k in metric_keys:
                    all_data[k].append(m[k])
                all_data["time"].append(t)

    n = len(all_data["perplexity"])
    if n < 10:
        logger.warning(f"Too few data points ({n}) for correlation heatmap")
        return

    all_keys = metric_keys + ["time"]
    n_metrics = len(all_keys)
    corr_matrix = np.zeros((n_metrics, n_metrics))

    for i, ki in enumerate(all_keys):
        for j, kj in enumerate(all_keys):
            arr_i = np.array(all_data[ki])
            arr_j = np.array(all_data[kj])
            if np.std(arr_i) == 0 or np.std(arr_j) == 0:
                corr_matrix[i, j] = 0
            else:
                corr_matrix[i, j] = np.corrcoef(arr_i, arr_j)[0, 1]

    fig, ax = plt.subplots(figsize=(7, 6))
    im = ax.imshow(corr_matrix, cmap="RdBu_r", vmin=-1, vmax=1, aspect="equal")

    ax.set_xticks(range(n_metrics))
    ax.set_yticks(range(n_metrics))
    ax.set_xticklabels(display_names, fontsize=FONT_TICK)
    ax.set_yticklabels(display_names, fontsize=FONT_TICK)

    # Annotate cells
    for i in range(n_metrics):
        for j in range(n_metrics):
            val = corr_matrix[i, j]
            color = "white" if abs(val) > 0.5 else "black"
            ax.text(j, i, f"{val:.2f}", ha="center", va="center",
                    fontsize=11, color=color, fontweight="bold")

    fig.colorbar(im, ax=ax, shrink=0.8, label="Pearson r")
    ax.set_title(f"Metric Correlations (n={n})", fontsize=FONT_TITLE, fontweight="bold")

    plt.tight_layout()
    path = PLOTS_DIR / "metrics_correlation.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


# --- Expert evaluation plots ---

EXPERT_DIR = RESULTS_DIR.parent / "expert"


def _load_expert_summaries() -> tuple[dict, dict]:
    """Load comparison and analysis summaries if available."""
    comp, anal = {}, {}
    comp_path = EXPERT_DIR / "comparison_summary.json"
    anal_path = EXPERT_DIR / "analysis_summary.json"
    if comp_path.exists():
        with open(comp_path) as f:
            comp = json.load(f)
    if anal_path.exists():
        with open(anal_path) as f:
            anal = json.load(f)
    return comp, anal


def plot_expert_scores(comp: dict, anal: dict) -> None:
    """Grouped bars: Expert Score by model × strategy."""
    if not anal:
        logger.warning("No expert analysis data for expert_scores plot")
        return

    models = [m for m in SHORT_NAMES if any(f"{m}/" in k for k in anal)]
    strategies = STRATEGY_ORDER

    fig, ax = plt.subplots(figsize=(14, 6))
    n_models = len(models)
    n_strats = len(strategies)
    bar_width = 0.8 / max(n_strats, 1)
    x = np.arange(n_models)

    for j, strat in enumerate(strategies):
        vals = []
        for model in models:
            key = f"{model}/{strat}"
            score = anal.get(key, {}).get("avg_overall_score", 0) or 0
            vals.append(score)
        offset = (j - n_strats / 2 + 0.5) * bar_width
        bars = ax.bar(x + offset, vals, bar_width * 0.9, label=strat,
                      color=COLORS_STRATEGY[j % len(COLORS_STRATEGY)],
                      edgecolor="white", linewidth=0.5)
        for bar, val in zip(bars, vals):
            if val:
                ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                        f"{val:.1f}", ha="center", va="bottom", fontsize=8)

    ax.set_xticks(x)
    ax.set_xticklabels([_short(m) for m in models], fontsize=FONT_TICK)
    ax.set_ylabel("Expert Score (1-10)", fontsize=FONT_AXIS)
    ax.set_title("Экспертная оценка по модели и стратегии", fontsize=FONT_TITLE, fontweight="bold")
    ax.legend(fontsize=9)
    ax.grid(axis="y", alpha=0.3)

    plt.tight_layout()
    path = PLOTS_DIR / "expert_scores_by_model.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


def plot_expert_prf1(comp: dict) -> None:
    """Grouped bars: Precision/Recall/F1 by model (focused strategy)."""
    if not comp:
        logger.warning("No comparison data for P/R/F1 plot")
        return

    models = [m for m in SHORT_NAMES if f"{m}/focused" in comp]
    if not models:
        return

    fig, ax = plt.subplots(figsize=(12, 6))
    x = np.arange(len(models))
    w = 0.25

    for i, (metric, label) in enumerate([
        ("avg_precision", "Precision"),
        ("avg_recall", "Recall"),
        ("avg_f1", "F1"),
    ]):
        vals = [comp.get(f"{m}/focused", {}).get(metric, 0) or 0 for m in models]
        ax.bar(x + (i - 1) * w, vals, w, label=label,
               color=["#2196F3", "#FF9800", "#4CAF50"][i], edgecolor="white")
        for xi, val in zip(x + (i - 1) * w, vals):
            if val:
                ax.text(xi, val, f"{val:.2f}", ha="center", va="bottom", fontsize=9)

    ax.set_xticks(x)
    ax.set_xticklabels([_short(m) for m in models], fontsize=FONT_TICK)
    ax.set_ylabel("Score", fontsize=FONT_AXIS)
    ax.set_title("Precision / Recall / F1 (стратегия focused)", fontsize=FONT_TITLE, fontweight="bold")
    ax.legend(fontsize=10)
    ax.grid(axis="y", alpha=0.3)
    ax.set_ylim(0, 1.1)

    plt.tight_layout()
    path = PLOTS_DIR / "expert_prf1_comparison.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


def plot_expert_vs_auto(summary: list[dict], comp: dict, anal: dict) -> None:
    """Scatter: Expert Score vs Composite Auto Score."""
    if not anal or not comp:
        return

    lookup = {(r["model"], r["strategy"]): r for r in summary}
    points = []

    for key, a in anal.items():
        if "/" not in key:
            continue
        model, strat = key.rsplit("/", 1)
        r = lookup.get((model, strat))
        if not r:
            continue

        sim = r.get("avg_context_similarity", 0) or 0
        conf = r.get("avg_avg_confidence", 0) or 0
        expert = a.get("avg_overall_score", 0) or 0
        f1 = comp.get(key, {}).get("avg_f1", 0) or 0
        auto_composite = 0.4 * sim + 0.4 * conf + 0.2 * f1
        if expert > 0:
            points.append((auto_composite, expert, model, strat))

    if len(points) < 3:
        return

    fig, ax = plt.subplots(figsize=(10, 7))
    for auto, expert, model, strat in points:
        ax.scatter(auto, expert, s=100, c=_mcolor(model),
                   marker={"focused": "o", "balanced": "s", "exhaustive": "D", "markers": "^"}.get(strat, "o"),
                   edgecolors="black", linewidth=0.5, zorder=5)
        ax.annotate(f"{_short(model)}\n{strat}", (auto, expert),
                    textcoords="offset points", xytext=(6, 6), fontsize=7)

    ax.set_xlabel("Composite Auto Score", fontsize=FONT_AXIS)
    ax.set_ylabel("Expert Score (1-10)", fontsize=FONT_AXIS)
    ax.set_title("Автоматические метрики vs Экспертная оценка", fontsize=FONT_TITLE, fontweight="bold")
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    path = PLOTS_DIR / "expert_vs_automatic.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


def plot_expert_radar_best(summary: list[dict], comp: dict, anal: dict) -> None:
    """Radar: best model (Gemma3 UD focused) with all metrics."""
    best_model = "gemma-3-12b-it-UD-IQ2_M"
    best_strat = "focused"
    key = f"{best_model}/{best_strat}"

    r = None
    for row in summary:
        if row.get("model") == best_model and row.get("strategy") == best_strat:
            r = row
            break
    if not r or key not in anal:
        return

    c = comp.get(key, {})
    a = anal.get(key, {})

    labels = ["1/PPL", "CtxSim", "Confidence", "Precision", "Recall", "Expert/10"]
    ppl = r.get("avg_perplexity", 1)
    values = [
        1.0 / max(ppl, 0.01),
        r.get("avg_context_similarity", 0) or 0,
        r.get("avg_avg_confidence", 0) or 0,
        c.get("avg_precision", 0) or 0,
        c.get("avg_recall", 0) or 0,
        (a.get("avg_overall_score", 0) or 0) / 10.0,
    ]

    # Normalize to [0, 1]
    max_vals = [1.0, 1.0, 1.0, 1.0, 1.0, 1.0]
    normed = [min(v / m, 1.0) for v, m in zip(values, max_vals)]

    angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
    angles += angles[:1]
    normed += normed[:1]

    fig, ax = plt.subplots(figsize=(7, 7), subplot_kw=dict(polar=True))
    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(labels, fontsize=FONT_TICK)
    ax.set_ylim(0, 1.05)

    ax.plot(angles, normed, linewidth=2.5, color=_mcolor(best_model))
    ax.fill(angles, normed, alpha=0.15, color=_mcolor(best_model))

    ax.set_title(f"Gemma3 UD / focused — все метрики", fontsize=FONT_TITLE,
                 fontweight="bold", pad=20)

    plt.tight_layout()
    path = PLOTS_DIR / "expert_radar_best.png"
    plt.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close()
    logger.info(f"Saved: {path}")


# --- LaTeX ---

def generate_latex_table(summary: list[dict]) -> str:
    """Generate LaTeX table for the thesis."""
    summary = sort_summary(summary)
    lines = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\small",
        r"\caption{Comparison of quantized models by prompt strategy}",
        r"\label{tab:benchmark}",
        r"\begin{tabular}{lp{2cm}ccccc}",
        r"\hline",
        r"Model & Strategy & Size & PPL $\downarrow$ & Sim $\uparrow$ & Problems & Time \\",
        r"\hline",
    ]
    prev_model = None
    for r in summary:
        model = r.get("model", "?")
        strategy = r.get("strategy", "?")
        size = _get_model_size_gb(model)
        ppl = r.get("avg_perplexity")
        sim = r.get("avg_context_similarity")
        probs = r.get("avg_problem_count")
        time_s = r.get("avg_time_sec")

        if prev_model and model != prev_model:
            lines.append(r"\hline")
        prev_model = model

        size_str = f"{size} GB" if size is not None else "---"
        # Escape underscores for LaTeX
        model_tex = model.replace("_", r"\_")
        row = (
            f"{model_tex} & {strategy} & {size_str} & "
            f"{f'{ppl:.2f}' if ppl else '---'} & "
            f"{f'{sim:.3f}' if sim else '---'} & "
            f"{f'{probs:.1f}' if probs else '---'} & "
            f"{f'{time_s:.1f}s' if time_s else '---'} \\\\"
        )
        lines.append(row)

    lines.extend([
        r"\hline",
        r"\end{tabular}",
        r"\end{table}",
    ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Analyze benchmark results (model × strategy)")
    parser.add_argument("--no-plots", action="store_true", help="Skip chart generation")
    args = parser.parse_args()

    summary = load_summary()
    print_summary_table(summary)

    if not args.no_plots:
        PLOTS_DIR.mkdir(parents=True, exist_ok=True)
        per_paper = load_per_paper_metrics()
        strategies = _discover_strategies(summary)

        # Original 7 charts
        plot_metrics_by_model_and_strategy(summary)
        plot_quality_vs_size(summary)
        plot_perplexity_boxplot(per_paper)
        for strategy in strategies:
            plot_time_heatmap(per_paper, strategy)

        # 8 new advanced charts
        plot_radar_models(summary)
        plot_quantization_delta(summary)
        plot_gemma3_vs_gemma4(summary)
        plot_strategy_trends(summary)
        plot_confidence_similarity_violin(per_paper)
        plot_pareto_speed_quality(summary)
        plot_problem_count_compliance(summary)
        plot_metrics_correlation(per_paper)

        # Expert evaluation plots (if data available)
        comp, anal = _load_expert_summaries()
        if comp or anal:
            logger.info("Generating expert evaluation plots...")
            plot_expert_scores(comp, anal)
            plot_expert_prf1(comp)
            plot_expert_vs_auto(summary, comp, anal)
            plot_expert_radar_best(summary, comp, anal)

        print(f"\nPlots saved to: {PLOTS_DIR}")

    # LaTeX
    latex = generate_latex_table(summary)
    latex_path = RESULTS_DIR / "benchmark_table.tex"
    with open(latex_path, "w", encoding="utf-8") as f:
        f.write(latex)
    print(f"LaTeX table: {latex_path}")

    # Detailed stats
    stats_path = RESULTS_DIR / "detailed_stats.json"
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(sort_summary(summary), f, ensure_ascii=False, indent=2)
    print(f"Detailed stats: {stats_path}")


if __name__ == "__main__":
    main()
