"""Generate a reproducible 100,000-record AI-contextual dataset in JSONL format."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import time

import numpy as np

DEFAULT_COUNT = 100_000
DEFAULT_DIM = 64
DEFAULT_SEED = 42
DEFAULT_OUTPUT = Path("data/dataset_100k.jsonl")

CATEGORIES = (
    "rag",
    "nlp",
    "cv",
    "mlops",
    "graph_ai",
    "llm",
    "feature_store",
    "agent_memory",
)

TOPIC_TEMPLATES = {
    "rag": (
        "Retrieval-Augmented Generation Pipeline",
        "Dense vector indexing and hybrid chunk retrieval for enterprise knowledge bases and academic chatbots.",
    ),
    "nlp": (
        "Transformer Language Representation",
        "Tokenization, attention mechanisms, and multilingual semantic classification over domain corpora.",
    ),
    "cv": (
        "Visual Feature Extraction Architecture",
        "Convolutional and vision transformer embeddings for document layout analysis and object detection.",
    ),
    "mlops": (
        "Model Deployment and Telemetry",
        "Automated model registry, drift monitoring, batch inference scheduling, and container resource tracking.",
    ),
    "graph_ai": (
        "Knowledge Graph Traversal Engine",
        "Entity-relation modeling, multi-hop curriculum reasoning, and GraphRAG context expansion queries.",
    ),
    "llm": (
        "Large Language Model Inference",
        "Context window management, prompt caching, latency optimization, and structured output verification.",
    ),
    "feature_store": (
        "Low-Latency Online Feature Serving",
        "Point-lookup feature vectors, real-time aggregation windows, and consistency between training and serving.",
    ),
    "agent_memory": (
        "Autonomous Agent Episodic Memory",
        "Long-term conversation state, semantic recall buffers, tool execution logs, and session checkpoints.",
    ),
}


def build_category_centroids(rng: np.random.Generator, dim: int) -> np.ndarray:
    """Create unit-normalized centroid vectors for each category."""
    raw = rng.normal(0.0, 1.0, size=(len(CATEGORIES), dim)).astype(np.float32)
    norms = np.linalg.norm(raw, axis=1, keepdims=True)
    return raw / np.maximum(norms, 1e-12)


def generate_dataset(count: int, dim: int, seed: int, output_path: Path) -> None:
    """Generate synthetic AI-contextual JSONL records with deterministic seed."""
    start_time = time.perf_counter()
    rng = np.random.default_rng(seed)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    centroids = build_category_centroids(rng, dim)

    cat_indices = rng.integers(0, len(CATEGORIES), size=count)
    token_counts = rng.integers(32, 513, size=count)
    base_dt = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    max_seconds = int((datetime(2026, 12, 15, 23, 59, 59, tzinfo=timezone.utc) - base_dt).total_seconds())
    time_offsets = rng.integers(0, max_seconds + 1, size=count)

    category_counts: Counter[str] = Counter()
    sample_record: dict | None = None
    batch_size = 5_000

    with output_path.open("w", encoding="utf-8", buffering=1024 * 1024) as f:
        for batch_start in range(0, count, batch_size):
            batch_end = min(batch_start + batch_size, count)
            b_len = batch_end - batch_start

            b_cats = cat_indices[batch_start:batch_end]
            noise = rng.normal(0.0, 0.35, size=(b_len, dim)).astype(np.float32)
            vecs = centroids[b_cats] + noise
            norms = np.linalg.norm(vecs, axis=1, keepdims=True)
            vecs = np.round(vecs / np.maximum(norms, 1e-12), 5)

            lines: list[str] = []
            for offset in range(b_len):
                idx = batch_start + offset
                cat_idx = int(b_cats[offset])
                cat = CATEGORIES[cat_idx]
                category_counts[cat] += 1
                title_base, desc_base = TOPIC_TEMPLATES[cat]

                doc_id = f"doc_{idx + 1:06d}"
                tok_val = int(token_counts[idx])
                ts = (base_dt + timedelta(seconds=int(time_offsets[idx]))).strftime("%Y-%m-%dT%H:%M:%SZ")
                record = {
                    "id": doc_id,
                    "title": f"{title_base} #{idx + 1:06d}",
                    "category": cat,
                    "content": (
                        f"[{cat.upper()}] {desc_base} "
                        f"Document {doc_id} benchmark payload with {tok_val} tokens."
                    ),
                    "token_count": tok_val,
                    "created_at": ts,
                    "embedding": vecs[offset].tolist(),
                }
                if sample_record is None:
                    sample_record = record
                lines.append(json.dumps(record, separators=(",", ":")))

            f.write("\n".join(lines) + "\n")

    elapsed = time.perf_counter() - start_time
    size_mb = output_path.stat().st_size / (1024 * 1024)

    print("=" * 64)
    print("DATASET GENERATION COMPLETE — KELOMPOK 20 (COUCHDB vs SURREALDB)")
    print("=" * 64)
    print(f"Output File     : {output_path.resolve()}")
    print(f"Total Records   : {count:,}")
    print(f"Embedding Dim   : {dim}")
    print(f"Random Seed     : {seed}")
    print(f"File Size       : {size_mb:.2f} MB")
    print(f"Elapsed Time    : {elapsed:.2f} s")
    print("Category Dist   :", ", ".join(f"{k}={category_counts[k]:,}" for k in CATEGORIES))
    if sample_record is not None:
        preview = dict(sample_record)
        preview["embedding"] = preview["embedding"][:4] + ["..."]
        print("Sample Record   :", json.dumps(preview, ensure_ascii=False))
    print("=" * 64)


def parse_args() -> argparse.Namespace:
    """Parse command-line options."""
    parser = argparse.ArgumentParser(description="Generate 100k AI dataset for NoSQL benchmark.")
    parser.add_argument("--count", type=int, default=DEFAULT_COUNT, help="Number of records (default: 100000)")
    parser.add_argument("--dim", type=int, default=DEFAULT_DIM, help="Embedding vector dimension (default: 64)")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Random seed (default: 42)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Output JSONL path")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    generate_dataset(args.count, args.dim, args.seed, args.output)
