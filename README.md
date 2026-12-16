# Benchmark Basis Data NoSQL untuk Kebutuhan AI: Apache CouchDB vs SurrealDB

Repositori tugas mata kuliah **12S3102 Basis Data Lanjut — Institut Teknologi Del** (Kelompok 20).

## Anggota Kelompok 20
- Kelvin Yohanes Putra (12S24018)
- Ika Maria Manurung
- Yesika Saragih

## Cara Menjalankan Ulang Eksperimen
1. Jalankan container database: `docker compose up -d`
2. Buat virtual environment & instal dependensi: `python -m venv .venv`, `.venv\Scripts\activate`, `pip install -r requirements.txt`
3. Generate dataset 100.000 record: `python scripts/generate_dataset.py`
4. Jalankan benchmark otomatis: `python scripts/run_benchmark.py`
