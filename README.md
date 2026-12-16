# Benchmark Basis Data NoSQL untuk Kebutuhan AI: Apache CouchDB vs SurrealDB

Repositori eksperimen dan dokumentasi tugas mata kuliah **12S3102 Basis Data Lanjut — Institut Teknologi Del** (**Kelompok 20**).

## Anggota Kelompok 20

| Nama Mahasiswa | NIM | Peran Utama |
| :--- | :---: | :--- |
| **Kelvin Yohanes Putra** | `12S24018` | Penanggung Jawab SurrealDB, Infrastruktur Docker & Eksperimen Benchmark |
| **Ika Maria Manurung** | `12S24021` | Penanggung Jawab Apache CouchDB, Pengujian CouchDB & Sintesis Perbandingan |
| **Yesika Saragih** | `12S24024` | Penanggung Jawab Paper Jurnal JICSA, Analisis Kebutuhan AI & Integritas Referensi |

---

## Spesifikasi Lingkungan Pengujian

| Komponen | Spesifikasi |
| :--- | :--- |
| **OS Host** | Microsoft Windows 11 Home Single Language 64-bit (WSL2 backend) |
| **CPU** | AMD Ryzen 5 5500U with Radeon Graphics (6 Core, 12 Thread, 2,10 GHz) |
| **RAM** | 16,0 GB DDR4 2667 MT/s (15,3 GB usable) |
| **Penyimpanan** | NVMe SSD (lokasi disk image Docker Desktop di Drive `D:\`) |
| **Docker** | Docker Engine `29.10.1` (`docker compose`) |
| **Python** | Python `3.13.13` (`requests 2.34.2`, `numpy 2.5.5`, `matplotlib 3.11.2`) |
| **Apache CouchDB** | `couchdb:3.4.2` (port `5984`, limit `2 CPU`, `2 GB RAM`) |
| **SurrealDB** | `surrealdb/surrealdb:v2.1.4` (port `8000`, RocksDB, limit `2 CPU`, `2 GB RAM`) |

---

## Struktur Direktori

```text
Tugas-Basdatlan/
├── docker-compose.yml              # Konfigurasi container CouchDB 3.4.2 & SurrealDB v2.1.4
├── requirements.txt                # Dependensi Python
├── scripts/
│   ├── generate_dataset.py         # Generator dataset 100.000 record AI (seed=42, 64-dim embedding)
│   ├── run_benchmark.py            # Benchmark 3x pengulangan (4 operasi wajib + HNSW Vector Search)
│   └── plot_results.py             # Pembuat 3 grafik perbandingan PNG
├── results/
│   ├── benchmark_raw.csv           # Data mentah hasil pengujian Run 1–3
│   ├── benchmark_summary.json      # Ringkasan statistik Mean ± SD, p95, p99, Disk, RAM
│   ├── bulk_throughput.png         # Grafik waktu Bulk Load & Throughput
│   ├── latency_comparison.png      # Grafik latensi Mean, p95, p99
│   └── resource_usage.png          # Grafik perbandingan Disk & RAM
├── screenshots/
│   ├── environment/                # Bukti Docker, dataset 100k, dan docker stats
│   ├── surrealdb/                  # Bukti eksekusi benchmark & query count SurrealDB
│   └── couchdb/                    # Bukti verifikasi sisi CouchDB (Fauxton)
└── docs/                           # Dokumen laporan dan paper JICSA
```

---

## Cara Menjalankan Ulang Eksperimen

1. **Jalankan container kedua basis data (dengan batas resource setara `2 CPU`, `2 GB RAM`):**
   ```powershell
   docker compose up -d
   ```
2. **Buat virtual environment & instal dependensi Python:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. **Generate dataset kontekstual AI (100.000 record, seed `42`, embedding 64 dimensi):**
   ```powershell
   python scripts/generate_dataset.py
   ```
4. **Jalankan benchmark otomatis (3 putaran penuh pada kedua basis data):**
   ```powershell
   python scripts/run_benchmark.py
   ```
   *(Jika terputus di tengah putaran, lanjutkan dari run yang tersimpan di `results/benchmark_raw.csv` dengan `python scripts/run_benchmark.py --resume`.)*
5. **Hasilkan grafik perbandingan PNG ke folder `results/`:**
   ```powershell
   python scripts/plot_results.py
   ```

---

## Ringkasan Hasil Benchmark (3 Putaran, 100.000 Record)

| Metrik / Operasi | Apache CouchDB (`3.4.2`) | SurrealDB (`v2.1.4`) |
| :--- | :---: | :---: |
| **Waktu Bulk Load 100.000 record** | `50,304 ± 2,697` detik | `76,294 ± 3,707` detik |
| **Throughput Bulk Insert** | `1991,613 ± 103,614` ops/s | `1312,740 ± 62,241` ops/s |
| **Read by Key (Mean / p95 / p99)** | `9,397 / 10,674 / 12,244` ms | `72,504 / 110,818 / 127,244` ms |
| **Read by Key Throughput** | `106,407 ± 1,671` ops/s | `13,843 ± 0,990` ops/s |
| **Query Filter (Mean / p95 / p99)** | `135,909 / 153,078 / 160,003` ms | `309,143 / 431,904 / 520,903` ms |
| **Query Filter Throughput** | `7,357 ± 0,064` ops/s | `3,347 ± 0,708` ops/s |
| **Update (Mean / p95 / p99)** | `84,570 / 90,808 / 96,109` ms | `79,778 / 120,292 / 138,387` ms |
| **Update Throughput** | `11,823 ± 0,136` ops/s | `12,610 ± 1,178` ops/s |
| **Vector Search Top-10 (5.000 vektor HNSW)** | Tidak didukung secara native | Mean `82,248` ms / p95 `169,592` ms / Recall@10 `90,667%` |
| **Ukuran Volume Disk Docker** | `113,467 ± 0,569` MB *(file DB: `91,89` MB)* | `514,467 ± 414,161` MB |
| **Penggunaan Memori RAM Container** | `200,067 ± 1,514` MB | `1031,410 ± 858,495` MB |
