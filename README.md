# Benchmark Basis Data NoSQL untuk Kebutuhan AI: Apache CouchDB vs SurrealDB

Repositori ini membandingkan **Apache CouchDB `3.4.2`** (document store berbasis Erlang/OTP dengan append-only B-tree, MVCC, dan replikasi multi-master) dan **SurrealDB `v2.1.4`** (basis data multi-model berbasis Rust dengan RocksDB, graf `RELATE`, transaksi ACID, dan pencarian vektor HNSW) pada 8 dimensi evaluasi (7 dimensi arsitektural + 1 dimensi eksperimen empiris 100.000 record) serta memetakan kecocokannya pada 5 tahapan pipeline AI dan studi kasus Chatbot Layanan Akademik IT Del berbasis RAG.

---

## Anggota Kelompok 20

| No | Nama Mahasiswa                 |     NIM     | Peran Utama                                                                       |
| :-: | :----------------------------- | :----------: | :-------------------------------------------------------------------------------- |
| 1 | **Kelvin Yohanes Putra** | `12S24018` | Penanggung Jawab SurrealDB, Infrastruktur Docker & Eksperimen Benchmark           |
| 2 | **Ika Maria Manurung**   | `12S24021` | Penanggung Jawab Apache CouchDB, Pengujian CouchDB & Sintesis Perbandingan        |
| 3 | **Yesika Nadia Saragih** | `12S24024` | Penanggung Jawab Paper Jurnal JICSA, Analisis Kebutuhan AI & Integritas Referensi |

---

## Dokumen Deliverable (`docs/`)

Seluruh luaran tertulis proyek akhir tersedia lengkap dalam format Word (`.docx`) dan PDF (`.pdf`) di folder [`docs/`](docs/):

| Deliverable                    |                               Format DOCX                               |                               Format PDF                               | Keterangan                                                                |
| :----------------------------- | :----------------------------------------------------------------------: | :--------------------------------------------------------------------: | :------------------------------------------------------------------------ |
| **Laporan Proyek Akhir** |    [`BDL_Kelompok20_Laporan.docx`](docs/BDL_Kelompok20_Laporan.docx)    |    [`BDL_Kelompok20_Laporan.pdf`](docs/BDL_Kelompok20_Laporan.pdf)    | Laporan lengkap Bahasa Indonesia (Bab 1–7, Daftar Pustaka APA, Lampiran) |
| **Paper Jurnal JICSA**   | [`BDL_Kelompok20_PaperJICSA.docx`](docs/BDL_Kelompok20_PaperJICSA.docx) | [`BDL_Kelompok20_PaperJICSA.pdf`](docs/BDL_Kelompok20_PaperJICSA.pdf) | Artikel ilmiah Bahasa Inggris sesuai template JICSA IT Del (13 halaman)   |

---

## Spesifikasi Lingkungan Pengujian

| Komponen                          | Spesifikasi Terukur                                                                                                                                 |
| :-------------------------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Sistem Operasi Host**     | Microsoft Windows 11 Home Single Language 64-bit (WSL2 backend)                                                                                     |
| **Prosesor (CPU)**          | AMD Ryzen 5 5500U with Radeon Graphics (6 Core, 12 Thread, Base 2,10 GHz)                                                                           |
| **Memori (RAM)**            | 16,0 GB DDR4 2667 MT/s (15,3 GB usable); batas kontainer `2 GB` per database                                                                      |
| **Penyimpanan**             | NVMe SSD (disk image Docker Desktop di Drive `D:\`)                                                                                               |
| **Docker Engine / Compose** | Docker Engine `29.10.1` (`build c48360f`) — Docker Desktop Windows & Docker Compose                                                            |
| **Python & Library Utama**  | Python `3.13.13` (`.venv`), `requests 2.34.2`, `numpy 2.5.5`, `matplotlib 3.11.2`                                                         |
| **Image Apache CouchDB**    | `couchdb:3.4.2` (port `5984`, batas `2 CPU`, `2 GB RAM`, volume `couchdb_data`)                                                           |
| **Image SurrealDB**         | `surrealdb/surrealdb:v2.1.4` (port `8000`, RocksDB `rocksdb:/mydata/mydatabase.db`, batas `2 CPU`, `2 GB RAM`, volume `surrealdb_data`) |

---

## Struktur Direktori

```text
Tugas-Basdatlan/
├── docker-compose.yml                          # Konfigurasi container CouchDB 3.4.2 & SurrealDB v2.1.4 (2 CPU, 2 GB RAM)
├── requirements.txt                            # Dependensi Python (requests, numpy, matplotlib)
├── README.md                                   # Dokumentasi repositori & panduan reproduksi eksperimen
├── scripts/
│   ├── generate_dataset.py                     # Generator dataset 100.000 record AI (seed=42, embedding 64-dim L2)
│   ├── run_benchmark.py                        # Skrip benchmark 3x pengulangan (4 operasi CRUD + HNSW Vector Search)
│   └── plot_results.py                         # Skrip pembuat 3 grafik perbandingan PNG
├── results/
│   ├── benchmark_raw.csv                       # Data mentah hasil pengujian per run (Run 1–3)
│   ├── benchmark_summary.json                  # Ringkasan statistik olahan (Mean ± SD, p95, p99, Disk, RAM)
│   ├── bulk_throughput.png                     # Grafik perbandingan waktu Bulk Load & Throughput
│   ├── latency_comparison.png                  # Grafik perbandingan latensi Mean, p95, p99
│   └── resource_usage.png                      # Grafik perbandingan penggunaan Disk & RAM
├── screenshots/
│   ├── environment/
│   │   ├── docker-ps.png                       # Bukti container Docker berjalan (docker compose up & docker ps)
│   │   ├── docker-stats.png                    # Bukti penggunaan resource container (docker stats --no-stream)
│   │   └── generate-dataset.png                # Bukti pembuatan dataset sintetis 100.000 record
│   └── surrealdb/
│       ├── surrealdb-benchmark-run.png         # Bukti eksekusi benchmark 3x pengulangan & tabel ringkasan
│       └── surrealdb-query-count.png           # Bukti verifikasi jumlah record (100.000 dokumen & 5.000 vektor HNSW)
└── docs/
    ├── BDL_Kelompok20_Laporan.docx             # Laporan proyek akhir (Word)
    ├── BDL_Kelompok20_Laporan.pdf              # Laporan proyek akhir (PDF)
    ├── BDL_Kelompok20_PaperJICSA.docx          # Paper ilmiah format JICSA (Word)
    └── BDL_Kelompok20_PaperJICSA.pdf           # Paper ilmiah format JICSA (PDF)
```

---

## Cara Menjalankan Ulang Eksperimen

1. **Jalankan kedua container basis data dengan batas resource setara (`2 CPU`, `2 GB RAM`):**

   ```powershell
   docker compose up -d
   docker ps
   ```
2. **Siapkan virtual environment & instal dependensi Python:**

   - Windows (PowerShell):
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\activate
     pip install -r requirements.txt
     ```
   - Linux / macOS:
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     pip install -r requirements.txt
     ```
3. **Bangkitkan dataset kontekstual AI (100.000 record, `seed=42`, embedding 64 dimensi):**

   ```powershell
   python scripts/generate_dataset.py
   ```

   *(Menghasilkan `data/dataset_100k.jsonl`, diabaikan oleh `.gitignore` karena berukuran ~158 MB.)*
4. **Jalankan benchmark otomatis (3 putaran penuh pada kedua basis data):**

   ```powershell
   python scripts/run_benchmark.py
   ```

   *(Jika eksekusi terhenti di tengah jalan, lanjutkan dari checkpoint di `results/benchmark_raw.csv` dengan `python scripts/run_benchmark.py --resume`.)*
5. **Hasilkan grafik perbandingan PNG ke folder `results/`:**

   ```powershell
   python scripts/plot_results.py
   ```
6. **Pantau resource atau bersihkan lingkungan setelah selesai:**

   ```powershell
   docker stats --no-stream
   # Untuk menghentikan container & menghapus volume agar pengujian ulang benar-benar bersih:
   docker compose down -v
   ```

---

## Metodologi & Batasan Eksperimen

- **Dataset Deterministik:** 100.000 dokumen JSON (`doc_000001` s.d. `doc_100000`) tersebar pada 8 kategori AI (`rag`, `nlp`, `cv`, `mlops`, `graph_ai`, `llm`, `feature_store`, `agent_memory`), `token_count` 32–512, timestamp ISO-8601, dan vektor embedding 64 dimensi ternormalisasi L2.
- **Skenario Pengujian (3x Pengulangan, Klien HTTP Sekuensial):**
  1. **Bulk Load:** 100.000 record (`batch=1.000` via `_bulk_docs` CouchDB; `batch=500` via `/sql INSERT` SurrealDB).
  2. **Point Read by Key:** 1.000 pembacaan ID acak.
  3. **Query Filter:** 100 kueri filter `category` + rentang `token_count` (`LIMIT 50`) menggunakan indeks komposit di kedua mesin.
  4. **Update:** 500 pembaruan record acak (`GET _rev` + `PUT` pada CouchDB; `UPDATE ... MERGE` pada SurrealDB).
  5. **Vector Search Top-10 & Recall@10 (khusus SurrealDB):** 50 kueri KNN pada indeks HNSW (`DIMENSION 64`, `TYPE F32`, `DIST COSINE`, `EFC 40`, `M 8`) atas 5.000 vektor terindeks (dikalibrasi agar aman di bawah batas `2 GB RAM`), dibandingkan dengan exact brute-force cosine similarity (NumPy).
- **Batasan Penting:** Pengujian dilakukan pada single-node Docker tanpa konkurensi melalui HTTP; ukuran batch bulk load berbeda (1.000 vs 500); volume Docker tidak direset antar-run; pengukuran Disk & RAM dilakukan satu kali per run setelah operasi 1–4 (sebelum indeks HNSW dibangun).

---

## Ringkasan Hasil Benchmark (3 Putaran, 100.000 Record)

Angka pada tabel berikut disajikan dalam format 2 angka desimal (selaras dengan Tabel 4.4 Laporan dan Table 3 Paper JICSA). Nilai mentah per putaran dan presisi penuh tersedia pada [`results/benchmark_raw.csv`](results/benchmark_raw.csv) dan [`results/benchmark_summary.json`](results/benchmark_summary.json).

| Metrik / Operasi                                     |            Apache CouchDB (`3.4.2`)            |                        SurrealDB (`v2.1.4`)                        |
| :--------------------------------------------------- | :-----------------------------------------------: | :------------------------------------------------------------------: |
| **Waktu Bulk Load 100.000 record**             |              `50,30 ± 2,70` detik              |                       `76,29 ± 3,71` detik                       |
| **Throughput Bulk Insert**                     |          `1.991,61 ± 103,61` ops/dtk          |                    `1.312,74 ± 62,24` ops/dtk                    |
| **Read by Key — Throughput**                  |            `106,41 ± 1,67` ops/dtk            |                      `13,84 ± 0,99` ops/dtk                      |
| **Read by Key — Latensi (Mean / p95 / p99)**  |            `9,40 / 10,67 / 12,24` ms            |                    `72,50 / 110,82 / 127,24` ms                    |
| **Query Filter — Throughput**                 |             `7,36 ± 0,06` ops/dtk             |                       `3,35 ± 0,71` ops/dtk                       |
| **Query Filter — Latensi (Mean / p95 / p99)** |          `135,91 / 153,08 / 160,00` ms          |                   `309,14 / 431,90 / 520,90` ms                   |
| **Update — Throughput**                       |             `11,82 ± 0,14` ops/dtk             |                      `12,61 ± 1,18` ops/dtk                      |
| **Update — Latensi (Mean / p95 / p99)**       |           `84,57 / 90,81 / 96,11` ms           |                    `79,78 / 120,29 / 138,39` ms                    |
| **Vector Search Top-10 (HNSW, 5.000 vektor)**  |           Tidak didukung secara native           | Mean `82,25` ms / p95 `169,59` ms / Recall@10 `90,67 ± 0,83%` |
| **Ukuran Volume Disk Docker (100k record)**    | `113,47 ± 0,57` MB *(file DB: `91,89` MB)* |                       `514,47 ± 414,16` MB                       |
| **Penggunaan Memori RAM Container**            |               `200,07 ± 1,51` MB               |                      `1.031,41 ± 858,50` MB                      |

### Visualisasi Hasil

|                 Bulk Load & Throughput                 |                Latensi (Mean, p95, p99)                |               Penggunaan Disk & RAM               |
| :----------------------------------------------------: | :-----------------------------------------------------: | :------------------------------------------------: |
| ![Bulk Load & Throughput](results/bulk_throughput.png) | ![Perbandingan Latensi](results/latency_comparison.png) | ![Penggunaan Resource](results/resource_usage.png) |

---

## Sintesis Rekomendasi untuk Pipeline AI

- **Apache CouchDB `3.4.2`** direkomendasikan untuk staging korpus latih mentah (ingest `1.991,61 ops/dtk`, disk ringkas `113,47 MB`, lampiran biner), lookup fitur berbasis ID (`9,40 ms` mean, RAM stabil `200,07 MB`), serta log audit & sinkronisasi offline multi-master antarunit/edge.
- **SurrealDB `v2.1.4`** direkomendasikan untuk backend RAG terpadu (indeks vektor HNSW native dengan Recall@10 `90,67%` + filter metadata `SCHEMAFULL`), GraphRAG berbasis relasi `RELATE`, serta memori agen AI transaksional ACID (`79,78 ms` mean update), dengan catatan menyediakan kapasitas RAM yang memadai untuk RocksDB dan indeks HNSW.
- **Arsitektur Hibrida (Studi Kasus Chatbot Layanan Akademik IT Del):** CouchDB berperan sebagai arsip dokumen resmi (pedoman, silabus PDF, revisi `_rev`) dan log audit, sementara worker menyinkronkan `_changes` feed ke SurrealDB untuk melayani pencarian vektor HNSW, traversal graf prasyarat mata kuliah–dosen (`RELATE`), dan memori sesi percakapan.
