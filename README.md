# Salon POS & Assignment (Python / FastAPI)

- `salon_pos/assignment.py` — algoritma alokasi (pure logic): akumulasi terkecil → `last_assigned_at` terlama → `id_karyawan`.
- `salon_pos/service.py`    — use case (rekomendasi, assign, selesai, batal, bayar, laporan).
- `salon_pos/repository.py`— interface `SalonRepository` + `PostgresRepository` (`FOR UPDATE` anti double-assign).
- `salon_pos/memory_repo.py`— in-memory untuk test/demo (meniru trigger DB).
- `salon_pos/api.py`       — REST API; service di-inject via `create_app(service=...)`.
- `sql/`                   — `patch_trigger_rating.sql` lalu `patch_v2_guard.sql` (jalankan berurutan).

## Jalankan
    pip install -r requirements.txt
    psql db_salon_pos -f sql/patch_trigger_rating.sql
    psql db_salon_pos -f sql/patch_v2_guard.sql
    DATABASE_URL=postgresql://user:pass@localhost/db_salon_pos \
    MANAGER_API_KEY=rahasia uvicorn salon_pos.api:app --reload
    # docs front end: http://localhost:8000/docs
    pytest

`MANAGER_API_KEY` opsional. Jika diisi, endpoint tulis & laporan wajib header `X-API-Key`.
`CORS_ORIGINS` opsional (pisah koma), default `*`.

## Endpoint
| Method | Path | Fungsi |
|---|---|---|
| GET | /layanan, /karyawan | master data |
| POST | /customers | daftar / ambil customer by no_hp |
| GET | /layanan/{id}/rekomendasi | rekomendasi + alternatif (`status`: OK / NO_CANDIDATE) |
| GET/POST | /reservasi | daftar / buat antrean |
| PATCH | /reservasi/{id} | ubah status antrean *(manager)* |
| GET | /penugasan?status=Proses | daftar tugas |
| POST | /penugasan | manager set harga → assign otomatis, atau override `id_karyawan` *(manager)* |
| POST | /penugasan/{id}/selesai | `{rating_customer?}` *(manager)* |
| POST | /penugasan/{id}/batal | batal, tidak masuk akumulasi *(manager)* |
| POST | /transaksi/{id}/bayar | `{metode_pembayaran}` *(manager)* |
| GET | /laporan/keuangan, /layanan, /karyawan | `?start=YYYY-MM-DD&end=YYYY-MM-DD` *(manager)* |

Error: `{"detail": "..."}` dengan 401 / 404 / 409 (konflik, mis. karyawan sibuk) / 422 (validasi).

Untuk tambah beberapa layanan dalam satu transaksi: kirim `id_transaksi` dari respons `POST /penugasan` pertama.
# Salon-app

## Tampilan GUI

### Penugasan

![Halaman Penugasan Salon POS](assets/salon-pos-penugasan.png)

### Pekerjaan aktif

![Halaman Pekerjaan aktif Salon POS](assets/salon-pos-pekerjaan-aktif.png)

### Data karyawan

![Halaman Data karyawan Salon POS](assets/salon-pos-data-karyawan.png)

### Laporan

![Halaman Laporan Salon POS](assets/salon-pos-laporan.png)
