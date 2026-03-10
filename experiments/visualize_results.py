#!/usr/bin/env python3
"""Visualize experiment results (ASCII-only console output)."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
    "font.size": 12,
    "axes.titlesize": 16,
    "axes.labelsize": 13,
    "xtick.labelsize": 11,
    "ytick.labelsize": 11,
    "legend.fontsize": 11,
    "figure.titlesize": 18,
    "axes.titleweight": "bold",
    "axes.labelweight": "bold",
    "figure.dpi": 600,
    "savefig.dpi": 600,
    "savefig.transparent": True,
})


def _load_results():
    results_file = Path(__file__).parent / "results" / "all_experiments.json"
    if not results_file.exists():
        print("No results file")
        return None
    with open(results_file, "r", encoding="utf-8") as f:
        return json.load(f)


def plot_combined_evaluation():
    data = _load_results()
    if data is None:
        return

    exp4 = data.get("experiments", {}).get("exp4_bug_detection", {})
    exp3 = data.get("experiments", {}).get("exp3_scalability", {})

    fig = plt.figure(figsize=(18, 5))
    fig.patch.set_alpha(0.0)

    # Left: pie chart
    ax1 = plt.subplot(1, 3, 1)
    ax1.patch.set_alpha(0.0)
    if exp4.get("status") == "completed":
        total = int(exp4.get("total_tests", 0) or 0)
        detected = int(exp4.get("bugs_detected", 0) or 0)
        missed = max(total - detected, 0)
        labels = [f"Detected\\n{detected}", f"Missed\\n{missed}"]
        sizes = [detected, missed]
        colors = ["#2ecc71", "#e74c3c"]
        wedges, texts, autotexts = ax1.pie(
            sizes,
            labels=labels,
            colors=colors,
            autopct="%1.1f%%",
            startangle=90,
            textprops={"fontsize": 13, "fontweight": "bold"},
            pctdistance=0.75,
            labeldistance=1.15,
        )
        for autotext in autotexts:
            autotext.set_fontsize(14)
            autotext.set_fontweight("bold")
            autotext.set_color("white")
        ax1.set_title("Bug Detection Coverage", fontsize=16, fontweight="bold", pad=12)

    # Middle: category bars
    ax2 = plt.subplot(1, 3, 2)
    ax2.patch.set_alpha(0.0)
    by_category = exp4.get("by_category", {})
    if by_category:
        cat_names = {
            "buffer_overflow": "Buffer\\nOF",
            "integer_overflow": "Integer\\nOF",
            "type_confusion": "Type\\nConf.",
            "use_after_free": "UAF",
            "real_bugs": "Real\\nBugs",
        }
        categories = [cat_names.get(k, k.replace("_", "\\n").title()) for k in by_category.keys()]
        rates = [float(v.get("rate", "0").replace("%", "")) for v in by_category.values()]

        bars = ax2.bar(categories, rates, color="#3498db", width=0.65, edgecolor="black", linewidth=1.2)
        ax2.set_title("Detection Rate by Category", fontsize=16, fontweight="bold", pad=12)
        ax2.set_ylabel("Detection Rate (%)", fontsize=13, fontweight="bold", labelpad=8)
        ax2.set_xlabel("Bug Type", fontsize=13, fontweight="bold", labelpad=8)
        ax2.set_ylim(0, 105)
        ax2.grid(True, alpha=0.25, axis="y", linestyle="--", linewidth=0.8)

        for bar, rate in zip(bars, rates):
            ax2.text(bar.get_x() + bar.get_width() / 2, rate + 3, f"{rate:.0f}%", ha="center", va="bottom", fontsize=11, fontweight="bold")

    # Right: scalability line
    ax3 = plt.subplot(1, 3, 3)
    ax3.patch.set_alpha(0.0)
    results = exp3.get("results", [])
    if results:
        sizes = [r["size"] for r in results]
        times = [r["time"] for r in results]

        ax3.plot(sizes, times, "o-", color="#3498db", linewidth=2.5, markersize=9, markeredgecolor="black", markeredgewidth=1.2)
        ax3.set_xlabel("Module Size (instructions)", fontsize=13, fontweight="bold", labelpad=8)
        ax3.set_ylabel("Time (seconds)", fontsize=13, fontweight="bold", labelpad=8)
        ax3.set_title("Verification Time Scalability", fontsize=16, fontweight="bold", pad=12)
        ax3.grid(True, alpha=0.25, linestyle="--", linewidth=0.8)

    plt.tight_layout(pad=1.5, w_pad=3.0)
    output = Path(__file__).parent / "results" / "evaluation_combined.png"
    plt.savefig(output, dpi=600, bbox_inches="tight", transparent=True, pad_inches=0.1)
    print(f"Saved COMBINED: {output}")
    plt.close()


def plot_bug_detection():
    data = _load_results()
    if data is None:
        return

    exp4 = data.get("experiments", {}).get("exp4_bug_detection", {})
    if exp4.get("status") != "completed":
        print("Bug detection experiment not completed")
        return

    total = int(exp4.get("total_tests", 0) or 0)
    detected = int(exp4.get("bugs_detected", 0) or 0)
    missed = max(total - detected, 0)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    fig.patch.set_alpha(0.0)
    ax1.patch.set_alpha(0.0)
    ax2.patch.set_alpha(0.0)

    labels = [f"Detected\\n{detected}", f"Missed\\n{missed}"]
    sizes = [detected, missed]
    colors = ["#2ecc71", "#e74c3c"]
    wedges, texts, autotexts = ax1.pie(
        sizes,
        labels=labels,
        colors=colors,
        autopct="%1.1f%%",
        startangle=90,
        textprops={"fontsize": 13, "fontweight": "bold"},
        pctdistance=0.75,
        labeldistance=1.15,
    )
    for autotext in autotexts:
        autotext.set_fontsize(14)
        autotext.set_fontweight("bold")
        autotext.set_color("white")
    ax1.set_title("Bug Detection Coverage", fontsize=16, fontweight="bold", pad=12)

    by_category = exp4.get("by_category", {})
    if not by_category:
        print("No category breakdown")
        return

    cat_names = {
        "buffer_overflow": "Buffer\\nOF",
        "integer_overflow": "Integer\\nOF",
        "type_confusion": "Type\\nConf.",
        "use_after_free": "UAF",
        "real_bugs": "Real\\nBugs",
    }
    categories = [cat_names.get(k, k.replace("_", "\\n").title()) for k in by_category.keys()]
    rates = [float(v.get("rate", "0").replace("%", "")) for v in by_category.values()]

    bars = ax2.bar(categories, rates, color="#3498db", width=0.65, edgecolor="black", linewidth=1.2)
    ax2.set_title("Detection Rate by Category", fontsize=16, fontweight="bold", pad=12)
    ax2.set_ylabel("Detection Rate (%)", fontsize=13, fontweight="bold", labelpad=8)
    ax2.set_xlabel("Bug Type", fontsize=13, fontweight="bold", labelpad=8)
    ax2.set_ylim(0, 105)
    ax2.grid(True, alpha=0.25, axis="y", linestyle="--", linewidth=0.8)

    for bar, rate in zip(bars, rates):
        ax2.text(bar.get_x() + bar.get_width() / 2, rate + 3, f"{rate:.0f}%", ha="center", va="bottom", fontsize=11, fontweight="bold")

    plt.tight_layout(pad=1.5, w_pad=2.5)
    output = Path(__file__).parent / "results" / "bug_detection.png"
    plt.savefig(output, dpi=600, bbox_inches="tight", transparent=True, pad_inches=0.1)
    print(f"Saved: {output}")
    plt.close()


def plot_scalability():
    data = _load_results()
    if data is None:
        return

    exp3 = data.get("experiments", {}).get("exp3_scalability", {})
    results = exp3.get("results", [])
    if not results:
        print("No scalability data")
        return

    sizes = [r["size"] for r in results]
    times = [r["time"] for r in results]

    fig, ax1 = plt.subplots(1, 1, figsize=(7, 5))
    fig.patch.set_alpha(0.0)
    ax1.patch.set_alpha(0.0)

    ax1.plot(sizes, times, "o-", color="#3498db", linewidth=2.5, markersize=9, markeredgecolor="black", markeredgewidth=1.2)
    ax1.set_xlabel("Module Size (instructions)", fontsize=13, fontweight="bold", labelpad=8)
    ax1.set_ylabel("Time (seconds)", fontsize=13, fontweight="bold", labelpad=8)
    ax1.set_title("Verification Time Scalability", fontsize=16, fontweight="bold", pad=12)
    ax1.grid(True, alpha=0.25, linestyle="--", linewidth=0.8)

    plt.tight_layout(pad=1.5, w_pad=2.5)
    output = Path(__file__).parent / "results" / "scalability.png"
    plt.savefig(output, dpi=600, bbox_inches="tight", transparent=True, pad_inches=0.1)
    print(f"Saved: {output}")
    plt.close()


def visualize_all():
    print("\n" + "=" * 60)
    print("GENERATING TRANSPARENT VISUALIZATIONS")
    print("DPI: 600")
    print("=" * 60 + "\n")

    plot_combined_evaluation()
    plot_bug_detection()
    plot_scalability()

    print("\n" + "=" * 60)
    print("All visualizations generated.")
    print("Check experiments/results/ for PNG files")
    print("=" * 60)


if __name__ == "__main__":
    visualize_all()
