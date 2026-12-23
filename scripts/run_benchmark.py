"""Benchmark Apache CouchDB 3.4.2 vs SurrealDB v2.1.4 on 100,000 AI records."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import time
from typing import Any

import numpy as np
import requests

COUCHDB_URL = "http://localhost:5984"
COUCHDB_AUTH = ("admin", "password123")
COUCHDB_DB = "ai_bench"

SURREAL_URL = "http://localhost:8000/sql"
SURREAL_AUTH = ("root", "root123")
SURREAL_NS = "benchmark"
SURREAL_DB = "ai_bench"
SURREAL_HEADERS = {
    "Accept": "application/json",
    "Content-Type": "text/plain; charset=utf-8",
    "surreal-ns": SURREAL_NS,
    "surreal-db": SURREAL_DB,
}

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


def parse_size_to_mb(size_str: str) -> float | None:
    """Convert Docker size string (e.g. '412.5MiB', '1.2GB', '950kB') to MB."""
    match = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z]+)\s*$", size_str)
    if not match:
        return None
    val = float(match.group(1))
    unit = match.group(2).lower()
    factors = {
        "b": 1.0 / (1024 * 1024),
        "kb": 1000.0 / (1024 * 1024),
        "kib": 1.0 / 1024,
        "mb": 1.0,
        "mib": 1.0,
        "gb": 1000.0,
        "gib": 1024.0,
    }
    return round(val * factors[unit], 2) if unit in factors else None


def get_docker_ram_mb() -> dict[str, float | None]:
    """Read current memory usage (MiB) for bdl_couchdb and bdl_surrealdb."""
    ram: dict[str, float | None] = {"couchdb": None, "surrealdb": None}
    try:
        proc = subprocess.run(
            ["docker", "stats", "--no-stream", "--format", "{{.Name}}|{{.MemUsage}}"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        for line in proc.stdout.splitlines():
            if "|" not in line:
                continue
            name, mem_part = line.split("|", 1)
            used_str = mem_part.split("/", 1)[0].strip()
            mb_val = parse_size_to_mb(used_str)
            if name.strip() == "bdl_couchdb":
                ram["couchdb"] = mb_val
            elif name.strip() == "bdl_surrealdb":
                ram["surrealdb"] = mb_val
    except Exception:
        pass
    return ram


def get_docker_volume_sizes_mb() -> dict[str, float | None]:
    """Read Docker local volume sizes (MB) for couchdb_data and surrealdb_data."""
    vols: dict[str, float | None] = {"couchdb": None, "surrealdb": None}
    try:
        proc = subprocess.run(
            ["docker", "system", "df", "-v"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        in_volumes = False
        for line in proc.stdout.splitlines():
            if "Local Volumes space usage:" in line:
                in_volumes = True
                continue
            if in_volumes:
                if line.strip().startswith("Build cache usage:"):
                    break
                parts = line.split()
                if len(parts) >= 3:
                    vol_name, size_token = parts[0], parts[-1]
                    if "couchdb_data" in vol_name:
                        vols["couchdb"] = parse_size_to_mb(size_token)
                    elif "surrealdb_data" in vol_name:
                        vols["surrealdb"] = parse_size_to_mb(size_token)
    except Exception:
        pass
    return vols


def compute_latency_stats(latencies_ms: list[float], total_elapsed_s: float) -> dict[str, float]:
    """Calculate mean, p95, p99 (ms), and throughput (ops/s) from latency samples."""
    arr = np.asarray(latencies_ms, dtype=np.float64)
    return {
        "mean_ms": round(float(np.mean(arr)), 4),
        "p95_ms": round(float(np.percentile(arr, 95)), 4),
        "p99_ms": round(float(np.percentile(arr, 99)), 4),
        "throughput_ops_s": round(len(latencies_ms) / max(total_elapsed_s, 1e-9), 2),
    }


def load_dataset(dataset_path: Path) -> tuple[list[dict[str, Any]], np.ndarray]:
    """Load JSONL dataset and build normalized float32 embedding matrix."""
    if not dataset_path.exists():
        raise FileNotFoundError(
            f"Dataset tidak ditemukan: {dataset_path}. Jalankan scripts/generate_dataset.py dulu."
        )
    records: list[dict[str, Any]] = []
    vectors: list[list[float]] = []
    with dataset_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            records.append(obj)
            vectors.append(obj["embedding"])

    mat = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    mat = mat / np.maximum(norms, 1e-12)
    return records, mat


def check_http_ok(resp: requests.Response, context: str) -> None:
    """Raise an informative HTTPError including response body snippet."""
    if resp.ok:
        return
    body_preview = resp.text.strip().replace("\n", " ")[:400]
    raise requests.HTTPError(
        f"[{context}] HTTP {resp.status_code}: {body_preview}",
        response=resp,
    )


def surreal_exec(
    session: requests.Session,
    sql: str,
    timeout: int = 120,
    headers: dict[str, str] | None = None,
    context: str = "SurrealDB /sql",
) -> list[dict[str, Any]]:
    """Execute SurrealQL via HTTP /sql and validate every statement status."""
    resp = session.post(
        SURREAL_URL,
        auth=SURREAL_AUTH,
        headers=headers or SURREAL_HEADERS,
        data=sql.encode("utf-8"),
        timeout=timeout,
    )
    check_http_ok(resp, context)
    payload = resp.json()
    for item in payload:
        if item.get("status") != "OK":
            raise RuntimeError(f"SurrealDB error ({context}): {item}")
    return payload


def ensure_surreal_ns_db(session: requests.Session) -> None:
    """Ensure benchmark namespace and database exist in SurrealDB."""
    base_headers = {
        "Accept": "application/json",
        "Content-Type": "text/plain; charset=utf-8",
    }
    surreal_exec(
        session,
        f"DEFINE NAMESPACE IF NOT EXISTS {SURREAL_NS}; "
        f"USE NS {SURREAL_NS}; "
        f"DEFINE DATABASE IF NOT EXISTS {SURREAL_DB};",
        headers=base_headers,
        context="SurrealDB init ns/db",
    )


def benchmark_couchdb_run(
    session: requests.Session,
    records: list[dict[str, Any]],
    read_ids: list[str],
    query_specs: list[tuple[str, int]],
    update_ids: list[str],
    batch_size: int = 1000,
) -> dict[str, Any]:
    """Run one full benchmark pass against Apache CouchDB."""
    db_url = f"{COUCHDB_URL}/{COUCHDB_DB}"

    del_resp = session.delete(db_url, auth=COUCHDB_AUTH, timeout=60)
    if del_resp.status_code not in (200, 202, 404):
        check_http_ok(del_resp, "CouchDB DELETE db")

    put_resp = session.put(db_url, auth=COUCHDB_AUTH, timeout=30)
    check_http_ok(put_resp, "CouchDB PUT db")

    # 1. Bulk Load
    print("  [CouchDB] 1/4 Bulk Load 100,000 records ...", flush=True)
    t0 = time.perf_counter()
    for start in range(0, len(records), batch_size):
        chunk = []
        for rec in records[start : start + batch_size]:
            doc = dict(rec)
            doc["_id"] = doc.pop("id")
            chunk.append(doc)
        r = session.post(
            f"{db_url}/_bulk_docs",
            auth=COUCHDB_AUTH,
            json={"docs": chunk},
            timeout=120,
        )
        check_http_ok(r, "CouchDB _bulk_docs")
        loaded = min(start + batch_size, len(records))
        if loaded % 20_000 == 0 or loaded == len(records):
            print(f"    -> Bulk loaded {loaded:,}/{len(records):,} records", flush=True)
    bulk_elapsed = time.perf_counter() - t0
    bulk_tps = round(len(records) / bulk_elapsed, 2)

    # Secondary index for fair filtered queries
    print("  [CouchDB] Membangun Mango index (category, token_count) ...", flush=True)
    idx_resp = session.post(
        f"{db_url}/_index",
        auth=COUCHDB_AUTH,
        json={
            "index": {"fields": ["category", "token_count"]},
            "ddoc": "idx_cat_tok_ddoc",
            "name": "idx_cat_tok",
            "type": "json",
        },
        timeout=300,
    )
    check_http_ok(idx_resp, "CouchDB _index")

    # Warmup Mango index (retry automatically if CouchDB returns 500 timeout while building index)
    warm_payload = {
        "selector": {"category": {"$eq": "rag"}, "token_count": {"$gte": 300}},
        "fields": ["_id", "title", "category", "token_count"],
        "limit": 50,
        "use_index": ["_design/idx_cat_tok_ddoc", "idx_cat_tok"],
    }
    max_warmup_attempts = 15
    for attempt in range(1, max_warmup_attempts + 1):
        warm_r = session.post(
            f"{db_url}/_find",
            auth=COUCHDB_AUTH,
            json=warm_payload,
            timeout=180,
        )
        if warm_r.ok:
            break
        if warm_r.status_code == 500 and attempt < max_warmup_attempts:
            print(
                f"    [CouchDB] Mango index masih dibangun di background, "
                f"mencoba lagi ({attempt}/{max_warmup_attempts}) ...",
                flush=True,
            )
            time.sleep(5)
            continue
        check_http_ok(warm_r, "CouchDB warmup _find")

    # 2. Read by Key
    print(f"  [CouchDB] 2/4 Read by Key ({len(read_ids):,} ops) ...", flush=True)
    read_lats: list[float] = []
    t_read_start = time.perf_counter()
    for doc_id in read_ids:
        t1 = time.perf_counter()
        r = session.get(f"{db_url}/{doc_id}", auth=COUCHDB_AUTH, timeout=30)
        check_http_ok(r, f"CouchDB GET {doc_id}")
        read_lats.append((time.perf_counter() - t1) * 1000.0)
    read_stats = compute_latency_stats(read_lats, time.perf_counter() - t_read_start)

    # 3. Query with Filter
    print(f"  [CouchDB] 3/4 Query Filter ({len(query_specs)} ops) ...", flush=True)
    query_lats: list[float] = []
    t_query_start = time.perf_counter()
    for cat, min_tok in query_specs:
        t1 = time.perf_counter()
        r = session.post(
            f"{db_url}/_find",
            auth=COUCHDB_AUTH,
            json={
                "selector": {"category": {"$eq": cat}, "token_count": {"$gte": min_tok}},
                "fields": ["_id", "title", "category", "token_count"],
                "limit": 50,
                "use_index": ["_design/idx_cat_tok_ddoc", "idx_cat_tok"],
            },
            timeout=60,
        )
        check_http_ok(r, "CouchDB _find")
        query_lats.append((time.perf_counter() - t1) * 1000.0)
    query_stats = compute_latency_stats(query_lats, time.perf_counter() - t_query_start)

    # 4. Update (GET current _rev + PUT updated document)
    print(f"  [CouchDB] 4/4 Update ({len(update_ids)} ops) ...", flush=True)
    update_lats: list[float] = []
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    t_upd_start = time.perf_counter()
    for idx, doc_id in enumerate(update_ids):
        t1 = time.perf_counter()
        cur = session.get(f"{db_url}/{doc_id}", auth=COUCHDB_AUTH, timeout=30)
        check_http_ok(cur, f"CouchDB GET for update {doc_id}")
        doc_obj = cur.json()
        doc_obj["token_count"] = 600 + (idx % 200)
        doc_obj["updated_at"] = now_iso
        upd = session.put(f"{db_url}/{doc_id}", auth=COUCHDB_AUTH, json=doc_obj, timeout=30)
        check_http_ok(upd, f"CouchDB PUT update {doc_id}")
        update_lats.append((time.perf_counter() - t1) * 1000.0)
    update_stats = compute_latency_stats(update_lats, time.perf_counter() - t_upd_start)

    db_info_resp = session.get(db_url, auth=COUCHDB_AUTH, timeout=30)
    check_http_ok(db_info_resp, "CouchDB GET db_info")
    db_info = db_info_resp.json()
    file_bytes = db_info.get("sizes", {}).get("file", 0)
    db_file_mb = round(file_bytes / (1024 * 1024), 2)

    ram_mb = get_docker_ram_mb()["couchdb"]
    vol_mb = get_docker_volume_sizes_mb()["couchdb"]

    return {
        "bulk_load_s": round(bulk_elapsed, 3),
        "bulk_throughput_ops_s": bulk_tps,
        "read": read_stats,
        "query_filter": query_stats,
        "update": update_stats,
        "disk_db_mb": db_file_mb,
        "disk_volume_mb": vol_mb,
        "ram_mb": ram_mb,
    }


def benchmark_surrealdb_run(
    session: requests.Session,
    records: list[dict[str, Any]],
    norm_matrix: np.ndarray,
    read_ids: list[str],
    query_specs: list[tuple[str, int]],
    update_ids: list[str],
    vector_query_indices: list[int],
    top_k: int = 10,
    batch_size: int = 500,
    vector_docs: int = 5000,
    keep_vec_table: bool = False,
) -> dict[str, Any]:
    """Run one full benchmark pass against SurrealDB."""
    ensure_surreal_ns_db(session)
    surreal_exec(
        session,
        "REMOVE INDEX IF EXISTS idx_vec_hnsw ON TABLE documents_vec; "
        "REMOVE TABLE IF EXISTS documents_vec; "
        "REMOVE INDEX IF EXISTS idx_embedding ON TABLE documents; "
        "REMOVE INDEX IF EXISTS idx_cat_tok ON TABLE documents; "
        "REMOVE TABLE IF EXISTS documents; "
        "DEFINE TABLE documents SCHEMALESS;",
        timeout=180,
        context="SurrealDB reset",
    )

    # 1. Bulk Load
    print("  [SurrealDB] 1/5 Bulk Load 100,000 records ...", flush=True)
    t0 = time.perf_counter()
    for start in range(0, len(records), batch_size):
        batch = records[start : start + batch_size]
        payload_json = json.dumps(batch, separators=(",", ":"))
        surreal_exec(
            session,
            f"INSERT INTO documents {payload_json};",
            timeout=120,
            context="SurrealDB bulk insert",
        )
        loaded = min(start + batch_size, len(records))
        if loaded % 20_000 == 0 or loaded == len(records):
            print(f"    -> Bulk loaded {loaded:,}/{len(records):,} records", flush=True)
    bulk_elapsed = time.perf_counter() - t0
    bulk_tps = round(len(records) / bulk_elapsed, 2)

    # Secondary index
    print("  [SurrealDB] Membangun secondary index (category, token_count) ...", flush=True)
    surreal_exec(
        session,
        "DEFINE INDEX idx_cat_tok ON TABLE documents COLUMNS category, token_count;",
        timeout=300,
        context="SurrealDB secondary index",
    )

    # Warmup filter query
    surreal_exec(
        session,
        "SELECT id, title, category, token_count FROM documents "
        "WHERE category = 'rag' AND token_count >= 300 LIMIT 50;",
        timeout=60,
        context="SurrealDB warmup filter",
    )

    # 2. Read by Key
    print(f"  [SurrealDB] 2/5 Read by Key ({len(read_ids):,} ops) ...", flush=True)
    read_lats: list[float] = []
    t_read_start = time.perf_counter()
    for doc_id in read_ids:
        t1 = time.perf_counter()
        surreal_exec(
            session,
            f"SELECT * FROM documents:{doc_id};",
            timeout=30,
            context=f"SurrealDB read {doc_id}",
        )
        read_lats.append((time.perf_counter() - t1) * 1000.0)
    read_stats = compute_latency_stats(read_lats, time.perf_counter() - t_read_start)

    # 3. Query with Filter
    print(f"  [SurrealDB] 3/5 Query Filter ({len(query_specs)} ops) ...", flush=True)
    query_lats: list[float] = []
    t_query_start = time.perf_counter()
    for cat, min_tok in query_specs:
        t1 = time.perf_counter()
        surreal_exec(
            session,
            f"SELECT id, title, category, token_count FROM documents "
            f"WHERE category = '{cat}' AND token_count >= {min_tok} LIMIT 50;",
            timeout=60,
            context="SurrealDB filter query",
        )
        query_lats.append((time.perf_counter() - t1) * 1000.0)
    query_stats = compute_latency_stats(query_lats, time.perf_counter() - t_query_start)

    # 4. Update
    print(f"  [SurrealDB] 4/5 Update ({len(update_ids)} ops) ...", flush=True)
    update_lats: list[float] = []
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    t_upd_start = time.perf_counter()
    for idx, doc_id in enumerate(update_ids):
        t1 = time.perf_counter()
        new_tok = 600 + (idx % 200)
        surreal_exec(
            session,
            f"UPDATE documents:{doc_id} MERGE {{ token_count: {new_tok}, updated_at: '{now_iso}' }};",
            timeout=30,
            context=f"SurrealDB update {doc_id}",
        )
        update_lats.append((time.perf_counter() - t1) * 1000.0)
    update_stats = compute_latency_stats(update_lats, time.perf_counter() - t_upd_start)

    # Measure 100k Disk & RAM right after Operations 1-4 (fair comparison before HNSW table)
    ram_mb = get_docker_ram_mb()["surrealdb"]
    vol_mb = get_docker_volume_sizes_mb()["surrealdb"]

    # 5. Native HNSW Vector Similarity Search (Top-K & Recall@K)
    dim = norm_matrix.shape[1]
    vec_count = min(vector_docs, len(records))
    print(
        f"  [SurrealDB] 5/5 Membangun HNSW Vector Index hemat RAM "
        f"(dim={dim}, EFC=40, M=8) & muat {vec_count:,} vektor ...",
        flush=True,
    )
    t_hnsw_start = time.perf_counter()
    surreal_exec(
        session,
        "DEFINE TABLE documents_vec SCHEMALESS; "
        f"DEFINE INDEX idx_vec_hnsw ON TABLE documents_vec FIELDS embedding "
        f"HNSW DIMENSION {dim} TYPE F32 DIST COSINE EFC 40 M 8;",
        timeout=180,
        context="SurrealDB define HNSW table",
    )
    vec_batch_size = 200
    for start in range(0, vec_count, vec_batch_size):
        sub = [
            {
                "id": r["id"],
                "category": r["category"],
                "embedding": r["embedding"],
            }
            for r in records[start : min(start + vec_batch_size, vec_count)]
        ]
        payload_json = json.dumps(sub, separators=(",", ":"))
        surreal_exec(
            session,
            f"INSERT INTO documents_vec {payload_json};",
            timeout=300,
            context="SurrealDB HNSW vector batch insert",
        )
        loaded_v = min(start + vec_batch_size, vec_count)
        if loaded_v % 1_000 == 0 or loaded_v == vec_count:
            print(f"    -> HNSW indexed {loaded_v:,}/{vec_count:,} vectors", flush=True)
    hnsw_build_s = round(time.perf_counter() - t_hnsw_start, 3)

    sub_matrix = norm_matrix[:vec_count]
    vec_lats: list[float] = []
    recalls: list[float] = []
    t_vec_start = time.perf_counter()
    for q_idx in vector_query_indices:
        q_vec_norm = sub_matrix[q_idx]
        scores = sub_matrix @ q_vec_norm
        top_exact_idx = np.argpartition(scores, -top_k)[-top_k:]
        exact_ids = {records[i]["id"] for i in top_exact_idx}

        q_list_str = json.dumps(records[q_idx]["embedding"], separators=(",", ":"))
        sql = (
            f"SELECT id, vector::distance::knn() AS dist FROM documents_vec "
            f"WHERE embedding <|{top_k},40|> {q_list_str} ORDER BY dist;"
        )
        t1 = time.perf_counter()
        res = surreal_exec(session, sql, timeout=60, context="SurrealDB HNSW KNN search")
        vec_lats.append((time.perf_counter() - t1) * 1000.0)

        rows = res[0].get("result", [])
        returned_ids = {str(r["id"]).replace("documents_vec:", "", 1) for r in rows}
        recalls.append(len(exact_ids & returned_ids) / float(top_k) * 100.0)

    vec_stats = compute_latency_stats(vec_lats, time.perf_counter() - t_vec_start)
    vec_stats["recall_at_k_pct"] = round(float(np.mean(recalls)), 2)
    vec_stats["hnsw_build_s"] = hnsw_build_s

    if not keep_vec_table:
        surreal_exec(
            session,
            "REMOVE INDEX IF EXISTS idx_vec_hnsw ON TABLE documents_vec; "
            "REMOVE TABLE IF EXISTS documents_vec;",
            timeout=120,
            context="SurrealDB cleanup HNSW table",
        )

    return {
        "bulk_load_s": round(bulk_elapsed, 3),
        "bulk_throughput_ops_s": bulk_tps,
        "read": read_stats,
        "query_filter": query_stats,
        "update": update_stats,
        "vector_search": vec_stats,
        "disk_volume_mb": vol_mb,
        "ram_mb": ram_mb,
    }


def agg_mean_sd(values: list[float | None]) -> dict[str, float | None]:
    """Compute sample mean and standard deviation (ddof=1 if len > 1)."""
    clean = [v for v in values if v is not None]
    if not clean:
        return {"mean": None, "sd": None}
    arr = np.asarray(clean, dtype=np.float64)
    ddof = 1 if len(arr) > 1 else 0
    return {
        "mean": round(float(np.mean(arr)), 3),
        "sd": round(float(np.std(arr, ddof=ddof)), 3),
    }


def summarize_db_runs(runs: list[dict[str, Any]], include_vector: bool = False) -> dict[str, Any]:
    """Aggregate repeated runs into Mean ± SD summary."""
    summary: dict[str, Any] = {
        "bulk_load_s": agg_mean_sd([r["bulk_load_s"] for r in runs]),
        "bulk_throughput_ops_s": agg_mean_sd([r["bulk_throughput_ops_s"] for r in runs]),
        "ram_mb": agg_mean_sd([r["ram_mb"] for r in runs]),
        "disk_volume_mb": agg_mean_sd([r["disk_volume_mb"] for r in runs]),
    }
    if "disk_db_mb" in runs[0]:
        summary["disk_db_mb"] = agg_mean_sd([r["disk_db_mb"] for r in runs])

    for op in ("read", "query_filter", "update"):
        summary[op] = {
            "mean_ms": agg_mean_sd([r[op]["mean_ms"] for r in runs]),
            "p95_ms": agg_mean_sd([r[op]["p95_ms"] for r in runs]),
            "p99_ms": agg_mean_sd([r[op]["p99_ms"] for r in runs]),
            "throughput_ops_s": agg_mean_sd([r[op]["throughput_ops_s"] for r in runs]),
        }

    if include_vector:
        summary["vector_search"] = {
            "mean_ms": agg_mean_sd([r["vector_search"]["mean_ms"] for r in runs]),
            "p95_ms": agg_mean_sd([r["vector_search"]["p95_ms"] for r in runs]),
            "p99_ms": agg_mean_sd([r["vector_search"]["p99_ms"] for r in runs]),
            "throughput_ops_s": agg_mean_sd([r["vector_search"]["throughput_ops_s"] for r in runs]),
            "recall_at_k_pct": agg_mean_sd([r["vector_search"]["recall_at_k_pct"] for r in runs]),
            "hnsw_build_s": agg_mean_sd([r["vector_search"]["hnsw_build_s"] for r in runs]),
        }
    return summary


def write_raw_csv(csv_path: Path, raw_rows: list[dict[str, Any]]) -> None:
    """Save per-run metrics into benchmark_raw.csv."""
    fieldnames = [
        "database",
        "run",
        "operation",
        "elapsed_s",
        "throughput_ops_s",
        "mean_ms",
        "p95_ms",
        "p99_ms",
        "recall_at_k_pct",
        "disk_db_mb",
        "disk_volume_mb",
        "ram_mb",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(raw_rows)


def extract_raw_rows(db_name: str, run_idx: int, res: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten one run result dictionary into CSV rows."""
    rows = [
        {
            "database": db_name,
            "run": run_idx,
            "operation": "bulk_load",
            "elapsed_s": res["bulk_load_s"],
            "throughput_ops_s": res["bulk_throughput_ops_s"],
            "mean_ms": "",
            "p95_ms": "",
            "p99_ms": "",
            "recall_at_k_pct": "",
            "disk_db_mb": res.get("disk_db_mb", ""),
            "disk_volume_mb": res.get("disk_volume_mb", ""),
            "ram_mb": res.get("ram_mb", ""),
        }
    ]
    for op in ("read", "query_filter", "update"):
        st = res[op]
        rows.append(
            {
                "database": db_name,
                "run": run_idx,
                "operation": op,
                "elapsed_s": "",
                "throughput_ops_s": st["throughput_ops_s"],
                "mean_ms": st["mean_ms"],
                "p95_ms": st["p95_ms"],
                "p99_ms": st["p99_ms"],
                "recall_at_k_pct": "",
                "disk_db_mb": res.get("disk_db_mb", ""),
                "disk_volume_mb": res.get("disk_volume_mb", ""),
                "ram_mb": res.get("ram_mb", ""),
            }
        )
    if "vector_search" in res:
        vs = res["vector_search"]
        rows.append(
            {
                "database": db_name,
                "run": run_idx,
                "operation": "vector_search_top10",
                "elapsed_s": vs["hnsw_build_s"],
                "throughput_ops_s": vs["throughput_ops_s"],
                "mean_ms": vs["mean_ms"],
                "p95_ms": vs["p95_ms"],
                "p99_ms": vs["p99_ms"],
                "recall_at_k_pct": vs["recall_at_k_pct"],
                "disk_db_mb": "",
                "disk_volume_mb": res.get("disk_volume_mb", ""),
                "ram_mb": res.get("ram_mb", ""),
            }
        )
    return rows


def _opt_float(val: Any) -> float | None:
    """Convert non-empty CSV string to float, else None."""
    if val is None:
        return None
    s = str(val).strip()
    return float(s) if s != "" else None


def load_existing_raw_csv(
    csv_path: Path,
) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    """Reconstruct completed CouchDB and SurrealDB runs from benchmark_raw.csv."""
    grouped: dict[tuple[str, int], dict[str, dict[str, str]]] = {}
    with csv_path.open("r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            db = row["database"].strip()
            run_num = int(row["run"])
            op = row["operation"].strip()
            grouped.setdefault((db, run_num), {})[op] = row

    couch_by_run: dict[int, dict[str, Any]] = {}
    surreal_by_run: dict[int, dict[str, Any]] = {}
    req_ops_base = ("bulk_load", "read", "query_filter", "update")

    for (db, run_num), ops in sorted(grouped.items()):
        if not all(k in ops for k in req_ops_base):
            continue
        bulk = ops["bulk_load"]
        base_dict: dict[str, Any] = {
            "bulk_load_s": float(bulk["elapsed_s"]),
            "bulk_throughput_ops_s": float(bulk["throughput_ops_s"]),
            "disk_volume_mb": _opt_float(bulk.get("disk_volume_mb")),
            "ram_mb": _opt_float(bulk.get("ram_mb")),
        }
        for op in ("read", "query_filter", "update"):
            r = ops[op]
            base_dict[op] = {
                "mean_ms": float(r["mean_ms"]),
                "p95_ms": float(r["p95_ms"]),
                "p99_ms": float(r["p99_ms"]),
                "throughput_ops_s": float(r["throughput_ops_s"]),
            }

        if db == "couchdb":
            base_dict["disk_db_mb"] = _opt_float(bulk.get("disk_db_mb"))
            couch_by_run[run_num] = base_dict
        elif db == "surrealdb" and "vector_search_top10" in ops:
            vs = ops["vector_search_top10"]
            base_dict["vector_search"] = {
                "mean_ms": float(vs["mean_ms"]),
                "p95_ms": float(vs["p95_ms"]),
                "p99_ms": float(vs["p99_ms"]),
                "throughput_ops_s": float(vs["throughput_ops_s"]),
                "recall_at_k_pct": float(vs["recall_at_k_pct"]),
                "hnsw_build_s": float(vs["elapsed_s"]),
            }
            surreal_by_run[run_num] = base_dict

    return couch_by_run, surreal_by_run


def fmt_ms(stat_obj: dict[str, float | None]) -> str:
    """Format Mean ± SD string safely."""
    if stat_obj["mean"] is None:
        return "N/A"
    return f"{stat_obj['mean']:.2f} ± {stat_obj['sd']:.2f}"


def print_summary_table(summary: dict[str, Any]) -> None:
    """Print clean console summary suitable for screenshot Gambar 4.3."""
    c = summary["couchdb"]
    s = summary["surrealdb"]
    print("\n" + "=" * 78)
    print("BENCHMARK SUMMARY (MEAN ± SD ACROSS 3 RUNS) — COUCHDB 3.4.2 vs SURREALDB v2.1.4")
    print("=" * 78)
    print(f"{'Metric / Operation':<38} | {'Apache CouchDB':<17} | {'SurrealDB':<17}")
    print("-" * 78)
    print(f"{'Bulk Load 100k (s)':<38} | {fmt_ms(c['bulk_load_s']):<17} | {fmt_ms(s['bulk_load_s']):<17}")
    print(f"{'Bulk Throughput (ops/s)':<38} | {fmt_ms(c['bulk_throughput_ops_s']):<17} | {fmt_ms(s['bulk_throughput_ops_s']):<17}")
    for label, key in (("Read by Key", "read"), ("Query Filter", "query_filter"), ("Update", "update")):
        c_p95_p99 = f"{c[key]['p95_ms']['mean']:.2f} / {c[key]['p99_ms']['mean']:.2f}"
        s_p95_p99 = f"{s[key]['p95_ms']['mean']:.2f} / {s[key]['p99_ms']['mean']:.2f}"
        print(f"{label + ' Mean (ms)':<38} | {fmt_ms(c[key]['mean_ms']):<17} | {fmt_ms(s[key]['mean_ms']):<17}")
        print(f"{label + ' p95 / p99 (ms)':<38} | {c_p95_p99:<17} | {s_p95_p99:<17}")
        print(f"{label + ' Throughput (ops/s)':<38} | {fmt_ms(c[key]['throughput_ops_s']):<17} | {fmt_ms(s[key]['throughput_ops_s']):<17}")
    vs = s["vector_search"]
    vs_mean_p95 = f"{vs['mean_ms']['mean']:.2f} / {vs['p95_ms']['mean']:.2f}"
    print(f"{'Vector Top-10 Mean / p95 (ms)':<38} | {'Not Native':<17} | {vs_mean_p95:<17}")
    print(f"{'Vector Recall@10 (%)':<38} | {'Not Native':<17} | {fmt_ms(vs['recall_at_k_pct']):<17}")
    print(f"{'Docker Volume Disk (MB)':<38} | {fmt_ms(c['disk_volume_mb']):<17} | {fmt_ms(s['disk_volume_mb']):<17}")
    print(f"{'Container RAM Usage (MB)':<38} | {fmt_ms(c['ram_mb']):<17} | {fmt_ms(s['ram_mb']):<17}")
    print("=" * 78)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run CouchDB vs SurrealDB benchmark.")
    parser.add_argument("--dataset", type=Path, default=Path("data/dataset_100k.jsonl"))
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--read-ops", type=int, default=1000)
    parser.add_argument("--query-ops", type=int, default=100)
    parser.add_argument("--update-ops", type=int, default=500)
    parser.add_argument("--vector-ops", type=int, default=50)
    parser.add_argument("--vector-docs", type=int, default=5000)
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Reuse completed runs from results/benchmark_raw.csv",
    )
    args = parser.parse_args()

    print(f"Loading dataset from {args.dataset} ...")
    records, norm_matrix = load_dataset(args.dataset)
    total = len(records)
    print(f"Loaded {total:,} records (embedding dim={norm_matrix.shape[1]}).")

    rng = np.random.default_rng(args.seed)
    read_ids = [records[int(i)]["id"] for i in rng.integers(0, total, size=args.read_ops)]
    update_ids = [records[int(i)]["id"] for i in rng.integers(0, total, size=args.update_ops)]
    query_specs = [
        (CATEGORIES[int(rng.integers(0, len(CATEGORIES)))], int(rng.integers(250, 420)))
        for _ in range(args.query_ops)
    ]
    vec_limit = min(args.vector_docs, total)
    vector_query_indices = [int(i) for i in rng.integers(0, vec_limit, size=args.vector_ops)]

    results_dir = Path("results")
    results_dir.mkdir(parents=True, exist_ok=True)
    raw_csv_path = results_dir / "benchmark_raw.csv"
    summary_json_path = results_dir / "benchmark_summary.json"

    couch_by_run: dict[int, dict[str, Any]] = {}
    surreal_by_run: dict[int, dict[str, Any]] = {}
    if args.resume and raw_csv_path.exists():
        couch_by_run, surreal_by_run = load_existing_raw_csv(raw_csv_path)
        print(
            f"[RESUME] Reusing completed runs — "
            f"CouchDB: {sorted(couch_by_run)}, SurrealDB: {sorted(surreal_by_run)}"
        )

    def collect_raw_rows() -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for idx in range(1, args.runs + 1):
            if idx in couch_by_run:
                rows.extend(extract_raw_rows("couchdb", idx, couch_by_run[idx]))
            if idx in surreal_by_run:
                rows.extend(extract_raw_rows("surrealdb", idx, surreal_by_run[idx]))
        return rows

    with requests.Session() as session:
        for run_idx in range(1, args.runs + 1):
            if run_idx in couch_by_run:
                print(f"\n--- Run {run_idx}/{args.runs}: Apache CouchDB 3.4.2 (SKIPPED - loaded from CSV) ---")
            else:
                print(f"\n--- Run {run_idx}/{args.runs}: Apache CouchDB 3.4.2 ---")
                c_res = benchmark_couchdb_run(session, records, read_ids, query_specs, update_ids)
                couch_by_run[run_idx] = c_res
                write_raw_csv(raw_csv_path, collect_raw_rows())
                print(
                    f"CouchDB Run {run_idx} done | Bulk={c_res['bulk_load_s']}s "
                    f"({c_res['bulk_throughput_ops_s']} ops/s) | Read={c_res['read']['mean_ms']}ms | "
                    f"Filter={c_res['query_filter']['mean_ms']}ms | Update={c_res['update']['mean_ms']}ms"
                )

            if run_idx in surreal_by_run:
                print(f"--- Run {run_idx}/{args.runs}: SurrealDB v2.1.4 (SKIPPED - loaded from CSV) ---")
            else:
                print(f"--- Run {run_idx}/{args.runs}: SurrealDB v2.1.4 ---")
                s_res = benchmark_surrealdb_run(
                    session,
                    records,
                    norm_matrix,
                    read_ids,
                    query_specs,
                    update_ids,
                    vector_query_indices,
                    top_k=args.top_k,
                    vector_docs=args.vector_docs,
                    keep_vec_table=(run_idx == args.runs),
                )
                surreal_by_run[run_idx] = s_res
                write_raw_csv(raw_csv_path, collect_raw_rows())
                print(
                    f"SurrealDB Run {run_idx} done | Bulk={s_res['bulk_load_s']}s "
                    f"({s_res['bulk_throughput_ops_s']} ops/s) | Read={s_res['read']['mean_ms']}ms | "
                    f"Filter={s_res['query_filter']['mean_ms']}ms | Update={s_res['update']['mean_ms']}ms | "
                    f"VecTop10={s_res['vector_search']['mean_ms']}ms (Recall={s_res['vector_search']['recall_at_k_pct']}%)"
                )

    couch_runs = [couch_by_run[i] for i in range(1, args.runs + 1)]
    surreal_runs = [surreal_by_run[i] for i in range(1, args.runs + 1)]

    summary = {
        "metadata": {
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "dataset_records": total,
            "embedding_dim": int(norm_matrix.shape[1]),
            "runs": args.runs,
            "seed": args.seed,
            "read_ops": args.read_ops,
            "query_ops": args.query_ops,
            "update_ops": args.update_ops,
            "vector_ops": args.vector_ops,
            "vector_docs": vec_limit,
            "hnsw_config": f"HNSW DIMENSION {norm_matrix.shape[1]} TYPE F32 DIST COSINE EFC 40 M 8",
            "top_k": args.top_k,
            "couchdb_image": "couchdb:3.4.2",
            "surrealdb_image": "surrealdb/surrealdb:v2.1.4",
        },
        "couchdb": summarize_db_runs(couch_runs, include_vector=False),
        "surrealdb": summarize_db_runs(surreal_runs, include_vector=True),
    }

    write_raw_csv(raw_csv_path, collect_raw_rows())
    summary_json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print_summary_table(summary)
    print(f"Saved raw CSV     : {raw_csv_path.resolve()}")
    print(f"Saved summary JSON: {summary_json_path.resolve()}")


if __name__ == "__main__":
    main()
