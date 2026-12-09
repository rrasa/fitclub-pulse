# FitClub Pulse

Proyek Data Warehouse yang mengubah transaksi klub kebugaran menjadi dashboard pendapatan. FitClub Pulse menggabungkan pembayaran **Membership**, penjualan **Day Pass**, dan **Merchandise** dalam satu tampilan Streamlit.

## Jalankan mode demo

Siapkan Python 3.11 atau lebih baru. Buka terminal di folder yang berisi `app.py`, lalu jalankan perintah berikut. Mode demo memakai data contoh yang sudah tertanam di aplikasi dan bisa dibuka tanpa PostgreSQL.

**Windows PowerShell**

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
~~~

**macOS atau Linux**

~~~bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py
~~~

Buka alamat lokal yang muncul di terminal, biasanya `http://localhost:8501`. Jika `config/.env` belum dibuat, **Pakai data demo** aktif saat aplikasi dibuka. Opsi ini juga tersedia di sidebar.

### Coba satu transaksi

1. Di sidebar, pilih periode **10 Februari 2024** sebagai tanggal awal dan akhir.
2. Pilih **Merchandise** sebagai satu-satunya sumber pendapatan.
3. Di **Ringkasan**, cek pendapatan **Rp255.000**, **2 baris transaksi**, dan **1 member aktif**.
4. Di **Produk**, cek tiga Handuk Mikrofiber senilai Rp180.000 dan satu Botol Minum senilai Rp75.000. Dua baris barang itu berasal dari satu struk.

## Alur data

~~~text
PostgreSQL operasional → staging → data warehouse → Streamlit
                          ETL         validasi
~~~

| Bagian | Fungsinya |
| --- | --- |
| Ringkasan | Menampilkan KPI, tren pendapatan bulanan, dan komposisi tiap sumber |
| Produk | Membandingkan unit terjual dan pendapatan per produk |
| Member | Menampilkan peringkat belanja dan sebaran kode pos |
| Pipeline ETL | Membaca status, durasi, dan hasil validasi dari log lokal |

Mode demo menjalankan dashboard dengan data contoh. Tab **Pipeline ETL** menampilkan status kosong jika log lokal belum tersedia.

## Struktur repo

- [app.py](app.py) berisi dashboard, filter, grafik Plotly, query, dan data demo.
- [etl/](etl/) berisi tahap extract, transform, load, dan validate.
- [.streamlit/config.toml](.streamlit/config.toml) berisi tema dashboard.
- [config/.env.example](config/.env.example) berisi contoh konfigurasi PostgreSQL.

## Mode PostgreSQL

Untuk memakai data sendiri, salin `config/.env.example` ke `config/.env` dan isi koneksinya. Pipeline memerlukan database operasional, staging, dan warehouse yang sudah memiliki skema sesuai modul ETL. Arsip proyek berisi kode pipeline. Pembuatan skema PostgreSQL adalah prasyarat sebelum menjalankan mode ini.

Setelah database siap, aktifkan virtual environment, jalankan `python -m etl.main` dari folder proyek, lalu buka dashboard dan nonaktifkan **Pakai data demo**. Riwayat eksekusi ditulis ke `logs/etl.log`.
