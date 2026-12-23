"""Generate publication-quality comparison charts from benchmark_summary.json."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

SUMMARY_PATH = Path("results/benchmark_summary.json")
RESULTS_DIR = Path("results")

COLOR_COUCHDB = "#1B365D"
COLOR_SURREAL = "#0F766E"
COLOR_ACCENT = "#D97706"


def annotate_bars(
    ax,
    bars,
    fmt: str = "{:.1f}",
    yerrs: list[float] | None = None,
) -> None:
    """Attach numeric labels above bar tops (accounting for error bars when given)."""
    for idx, bar in enumerate(bars):
        height = bar.get_height()
        offset_y = height + (yerrs[idx] if yerrs is not None else 0.0)
        ax.annotate(
            fmt.format(height),
            xy=(bar.get_x() + bar.get_width() / 2.0, offset_y),
            xytext=(0, 5 if yerrs is not None else 4),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=9,
            fontweight="bold",
        )


def plot_bulk_throughput(summary: dict) -> Path:
    """Create bulk_throughput.png comparing Bulk Load time & operation throughput."""
    c = summary["couchdb"]
    s = summary["surrealdb"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5), dpi=300)
    fig.suptitle(
        "Apache CouchDB 3.4.2 vs SurrealDB v2.1.4 — Bulk Load & Throughput (3 Runs)",
        fontsize=13,
        fontweight="bold",
    )

    # Left panel: Bulk Load Time (s)
    dbs = ["Apache CouchDB", "SurrealDB"]
    bulk_means = [c["bulk_load_s"]["mean"], s["bulk_load_s"]["mean"]]
    bulk_sds = [c["bulk_load_s"]["sd"], s["bulk_load_s"]["sd"]]
    bars1 = ax1.bar(
        dbs,
        bulk_means,
        yerr=bulk_sds,
        capsize=5,
        color=[COLOR_COUCHDB, COLOR_SURREAL],
        width=0.5,
    )
    ax1.set_title("Waktu Bulk Load 100.000 Record (Lebih Rendah Lebih Baik)")
    ax1.set_ylabel("Waktu (detik)")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    ax1.set_ylim(0, max(m + s for m, s in zip(bulk_means, bulk_sds)) * 1.22)
    annotate_bars(ax1, bars1, "{:.2f}s", yerrs=bulk_sds)

    # Right panel: Throughput (ops/s)
    ops_labels = ["Bulk Insert", "Read by Key", "Query Filter", "Update"]
    c_tps = [
        c["bulk_throughput_ops_s"]["mean"],
        c["read"]["throughput_ops_s"]["mean"],
        c["query_filter"]["throughput_ops_s"]["mean"],
        c["update"]["throughput_ops_s"]["mean"],
    ]
    s_tps = [
        s["bulk_throughput_ops_s"]["mean"],
        s["read"]["throughput_ops_s"]["mean"],
        s["query_filter"]["throughput_ops_s"]["mean"],
        s["update"]["throughput_ops_s"]["mean"],
    ]

    x = np.arange(len(ops_labels))
    w = 0.36
    b_c = ax2.bar(x - w / 2, c_tps, w, label="Apache CouchDB", color=COLOR_COUCHDB)
    b_s = ax2.bar(x + w / 2, s_tps, w, label="SurrealDB", color=COLOR_SURREAL)
    ax2.set_title("Throughput Operasi (Lebih Tinggi Lebih Baik)")
    ax2.set_ylabel("Throughput (ops/detik)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(ops_labels)
    ax2.legend()
    ax2.grid(axis="y", linestyle="--", alpha=0.4)
    ax2.set_ylim(0, max(c_tps + s_tps) * 1.22)
    annotate_bars(ax2, b_c, "{:.0f}")
    annotate_bars(ax2, b_s, "{:.0f}")

    plt.tight_layout()
    out = RESULTS_DIR / "bulk_throughput.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    return out


def plot_latency_comparison(summary: dict) -> Path:
    """Create latency_comparison.png showing Mean, p95, and p99 latencies."""
    c = summary["couchdb"]
    s = summary["surrealdb"]

    ops = [("Read by Key", "read"), ("Query Filter", "query_filter"), ("Update", "update")]
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.8), dpi=300)
    fig.suptitle(
        "Perbandingan Latensi Mean, p95, dan p99 (ms — Lebih Rendah Lebih Baik)",
        fontsize=13,
        fontweight="bold",
    )

    percentiles = [("Mean", "mean_ms"), ("p95", "p95_ms"), ("p99", "p99_ms")]
    x = np.arange(len(percentiles))
    w = 0.35

    for ax, (title, key) in zip(axes, ops):
        c_vals = [c[key][p_key]["mean"] for _, p_key in percentiles]
        s_vals = [s[key][p_key]["mean"] for _, p_key in percentiles]
        bc = ax.bar(x - w / 2, c_vals, w, label="Apache CouchDB", color=COLOR_COUCHDB)
        bs = ax.bar(x + w / 2, s_vals, w, label="SurrealDB", color=COLOR_SURREAL)
        ax.set_title(title)
        ax.set_ylabel("Latensi (ms)")
        ax.set_xticks(x)
        ax.set_xticklabels([p_lbl for p_lbl, _ in percentiles])
        ax.grid(axis="y", linestyle="--", alpha=0.4)
        ax.set_ylim(0, max(c_vals + s_vals) * 1.25)
        annotate_bars(ax, bc, "{:.2f}")
        annotate_bars(ax, bs, "{:.2f}")
        ax.legend(fontsize=8)

    vs = s["vector_search"]
    fig.text(
        0.5,
        0.01,
        f"Catatan Vector Search Top-10 Native (SurrealDB HNSW): "
        f"Mean = {vs['mean_ms']['mean']:.2f} ms | p95 = {vs['p95_ms']['mean']:.2f} ms | "
        f"Recall@10 = {vs['recall_at_k_pct']['mean']:.1f}% (CouchDB tidak mendukung secara native)",
        ha="center",
        fontsize=9,
        style="italic",
        color=COLOR_ACCENT,
    )

    plt.tight_layout(rect=[0, 0.05, 1, 0.94])
    out = RESULTS_DIR / "latency_comparison.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    return out


def plot_resource_usage(summary: dict) -> Path:
    """Create resource_usage.png comparing disk volume footprint and RAM usage."""
    c = summary["couchdb"]
    s = summary["surrealdb"]

    c_disk = c["disk_volume_mb"]["mean"] if c["disk_volume_mb"]["mean"] is not None else (c.get("disk_db_mb", {}).get("mean") or 0.0)
    s_disk = s["disk_volume_mb"]["mean"] or 0.0
    c_ram = c["ram_mb"]["mean"] or 0.0
    s_ram = s["ram_mb"]["mean"] or 0.0

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.6), dpi=300)
    fig.suptitle(
        "Perbandingan Penggunaan Resource Disk & Memori RAM (100.000 Record)",
        fontsize=13,
        fontweight="bold",
    )

    dbs = ["Apache CouchDB", "SurrealDB"]
    b1 = ax1.bar(dbs, [c_disk, s_disk], color=[COLOR_COUCHDB, COLOR_SURREAL], width=0.48)
    ax1.set_title("Ukuran Volume Penyimpanan Disk (MB)")
    ax1.set_ylabel("Ukuran (MB)")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    ax1.set_ylim(0, max(c_disk, s_disk, 1.0) * 1.25)
    annotate_bars(ax1, b1, "{:.1f}")

    b2 = ax2.bar(dbs, [c_ram, s_ram], color=[COLOR_COUCHDB, COLOR_SURREAL], width=0.48)
    ax2.set_title("Penggunaan Memori RAM Container (MB)")
    ax2.set_ylabel("Memori (MB)")
    ax2.grid(axis="y", linestyle="--", alpha=0.4)
    ax2.set_ylim(0, max(c_ram, s_ram, 1.0) * 1.25)
    annotate_bars(ax2, b2, "{:.1f}")

    plt.tight_layout()
    out = RESULTS_DIR / "resource_usage.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    return out


def main() -> None:
    if not SUMMARY_PATH.exists():
        raise FileNotFoundError(
            f"File {SUMMARY_PATH} tidak ditemukan. Jalankan scripts/run_benchmark.py terlebih dahulu."
        )
    summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    p1 = plot_bulk_throughput(summary)
    p2 = plot_latency_comparison(summary)
    p3 = plot_resource_usage(summary)
    print("Grafik berhasil dibuat:")
    for p in (p1, p2, p3):
        print(f" - {p.resolve()}")


if __name__ == "__main__":
    main()
