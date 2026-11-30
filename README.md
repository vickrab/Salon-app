# Salon POS dan manajemen karyawan

Aplikasi Python dengan tiga tampilan desktop Tkinter dan satu backend FastAPI.
Alur yang terhubung: customer booking/onsite -> antrean owner -> penugasan ->
pekerjaan karyawan -> pembayaran -> laporan dan komisi. Owner menjalankan peran
Manager pada database. Chat/konsultasi belum diimplementasikan.

## Coba demo di Windows

Jalankan dari folder proyek. Lingkungan `.venv` lokal sudah disiapkan pada laptop
ini. Untuk instalasi baru:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Terminal backend (biarkan berjalan):

```powershell
.\.venv\Scripts\python.exe -m uvicorn salon_pos.demo:create_demo_app --factory --host 127.0.0.1 --port 8000
```

Buka masing-masing GUI di terminal terpisah:

```powershell
# Customer, tanpa kunci owner
.\.venv\Scripts\python.exe app.py --customer
# Owner, masukkan owner-demo ketika diminta
.\.venv\Scripts\python.exe app.py
# Karyawan, masukkan sari-demo atau dewi-demo ketika diminta
.\.venv\Scripts\python.exe app.py --employee
```

Kunci demo hanya untuk server demo lokal. Data demo hilang ketika server berhenti.
Backend standar tidak pernah beralih diam-diam ke penyimpanan demo.

## Alur mencoba seluruh tampilan

1. Customer: pilih layanan dari menu, isi nama dan nomor HP. Pilih **Walk-in**
   untuk kedatangan onsite saat ini, atau **Booking** untuk waktu mendatang.
   Tanggal/jam menggunakan UTC+07:00. Klik **Kirim booking**.
2. Customer diarahkan ke **Status kunjungan**. Simpan nomor dan kode akses rahasia;
   keduanya bisa dimasukkan lagi setelah aplikasi ditutup. Jangan bagikan kode.
3. Owner: pada **Antrean booking**, pilih baris berstatus Menunggu, lalu
   **Proses booking**. Pilih manager, periksa harga disepakati, klik **Cari karyawan**,
   lalu **Konfirmasi penugasan**. Pemilihan otomatis mengikuti skill, ketersediaan,
   akumulasi nilai terkecil, giliran terlama, lalu ID karyawan.
4. Karyawan: di **Pekerjaan & komisi**, pilih pekerjaan sendiri dan klik
   **Selesaikan pekerjaan**. Owner juga dapat menyelesaikan pekerjaan atau
   membatalkannya lewat **Pekerjaan aktif**.
5. Customer: buka status dan pilih pekerjaan selesai untuk memberi rating 1-5.
   Rating hanya dapat diisi sekali. Owner dapat memasukkan rating customer saat
   menyelesaikan pekerjaan jika customer memberikannya langsung.
6. Owner: pilih filter **Selesai, belum dibayar**, pilih pekerjaan, pilih metode,
   lalu **Catat pembayaran** setelah uang benar-benar diterima. Pembayaran berlaku
   untuk seluruh transaksi. Transaksi yang masih mempunyai pekerjaan Proses ditolak.
7. Customer melihat antrean Selesai dan pembayaran Lunas. Karyawan melihat nilai
   layanan, komisi tercatat, serta komisi dari transaksi lunas. Owner membuka
   **Laporan**, memilih bulan/tahun, dan melihat penerimaan serta performa karyawan.

Antrean, pekerjaan, data karyawan, dan status customer disegarkan setiap 5 detik
saat halamannya dibuka. Tombol Muat ulang tersedia juga. Laporan diambil ulang saat
halaman dibuka atau tombol Tampilkan ditekan. Permintaan jaringan tidak membekukan
GUI. Jika koneksi putus saat mengubah data, periksa status sebelum mengulang aksi.

Booking adalah permintaan kunjungan, bukan jaminan slot: jam buka dan kapasitas
jadwal belum dimodelkan. Satu booking memilih satu layanan; API transaksi tetap
mendukung beberapa layanan dalam transaksi yang sama sebelum lunas.
Komisi tercatat bukan bukti transfer gaji kepada karyawan. Laporan keuangan
menghitung penerimaan saat pembayaran dan sisa setelah komisi, belum biaya usaha lain.

## PostgreSQL untuk penyimpanan permanen

Untuk database salon yang sudah memiliki tabel dan master data, gunakan launcher:

```powershell
# Pemeriksaan saja, tidak mengubah database:
.\.venv\Scripts\python.exe start_server.py --check
# Terapkan patch lalu periksa (jalankan saat backend lain sudah dihentikan):
.\.venv\Scripts\python.exe start_server.py --migrate --check
# Jalankan backend untuk ketiga tampilan:
.\.venv\Scripts\python.exe start_server.py
```

Tekan Enter untuk host `localhost`, port `5432`, database `db_salon_pos`, dan
username `postgres`, atau isi nilai sebenarnya. Password diminta tanpa ditampilkan.
Launcher memakai `DATABASE_URL` bila sudah tersedia. Kunci owner dan setiap
Stylist/Therapist juga diminta tanpa ditampilkan bila belum dikonfigurasi melalui
environment; gunakan kunci yang sama saat masuk GUI peran terkait. Kunci harus unik.
Kredensial tidak ditulis ke file, jadi masukkan kembali saat server dimulai ulang.
Launcher memeriksa schema `public`, patch, trigger, Manager, serta kecocokan skill
karyawan untuk setiap layanan. Ia tidak membuat master data atau merestore backup.
Patch selesai disimpan satu per satu; jika gagal, perbaiki penyebab dan ulangi
`--migrate`. Opsi ini tidak dijalankan otomatis saat memulai server biasa.

Backend standar memerlukan `DATABASE_URL`. Untuk database baru, buat database lalu
jalankan DDL dan patch secara berurutan. Untuk database yang sudah ada, jalankan
hanya patch yang belum diterapkan; jangan ulangi DDL atau restore backup ke data aktif.

```powershell
# Hanya untuk database baru yang masih kosong:
psql -X -v ON_ERROR_STOP=1 -d db_salon_pos -f 'DDL - CREATE TABLE.sql'
# Patch berurutan untuk schema yang telah ada:
psql -X -v ON_ERROR_STOP=1 -d db_salon_pos -f sql/patch_trigger_rating.sql
psql -X -v ON_ERROR_STOP=1 -d db_salon_pos -f sql/patch_v2_guard.sql
psql -X -v ON_ERROR_STOP=1 -d db_salon_pos -f sql/patch_v3_booking.sql
psql -X -v ON_ERROR_STOP=1 -d db_salon_pos -f sql/patch_v4_connected.sql
```

Patch v3 menambahkan pilihan layanan reservasi. Patch v4 menambahkan hash kode
booking, waktu pembayaran, dan memastikan trigger penugasan/komisi terpasang.
Keduanya menjaga data lama dan aman dijalankan ulang. Booking lama tanpa kode akses
masih dapat dikelola owner; tidak mendapat akses customer secara otomatis.
Pembayaran lama tanpa waktu_bayar memakai waktu_transaksi untuk laporan historis.

Isi master skill, layanan, karyawan berperan Manager, Stylist/Therapist, dan relasi
karyawan_skills. Gunakan ID karyawan sebenarnya pada konfigurasi akses berikut:

```powershell
$env:DATABASE_URL = 'postgresql://USER:PASSWORD@localhost/db_salon_pos'
$env:MANAGER_API_KEY = 'GANTI_KUNCI_OWNER'
$env:EMPLOYEE_API_KEYS = '{"1":"GANTI_KUNCI_SARI","2":"GANTI_KUNCI_DEWI"}'
.\.venv\Scripts\python.exe -m uvicorn salon_pos.api:app --host 127.0.0.1 --port 8000
```

Pada GUI, masukkan kunci saat diminta. Alternatif: set `MANAGER_API_KEY` hanya pada
terminal owner, atau `EMPLOYEE_API_KEY` pada terminal karyawan. GUI customer tidak
mengirim kedua kunci tersebut. `SALON_API_URL` mengatur alamat backend GUI,
default `http://127.0.0.1:8000`.

Backend standar menolak akses owner bila MANAGER_API_KEY belum dikonfigurasi.
Kunci karyawan mengidentifikasi karyawan di server; mengubah ID di client tidak
memberi akses ke pekerjaan orang lain. Konfigurasi kunci adalah akses sederhana,
belum pengelolaan akun/password. Deployment internet, HTTPS, dan pengelolaan akun
bukan bagian dari setup localhost ini. Jangan memakai kunci demo untuk data nyata.
Nomor HP booking baru dinormalisasi ke +62; format kontak data lama belum dimigrasi.

## API

Dokumentasi interaktif tersedia di `http://127.0.0.1:8000/docs` saat backend berjalan.

| Method | Path | Akses dan fungsi |
|---|---|---|
| GET | /layanan | Publik: menu dan harga dasar |
| POST | /bookings | Publik: nama_lengkap, no_hp, id_layanan, tipe_kedatangan, waktu_booking (wajib untuk Booking), catatan_request opsional |
| GET | /bookings/{id} | Header X-Booking-Token: status booking dan pekerjaan tanpa data komisi |
| POST | /bookings/{id}/rating | X-Booking-Token: id_penugasan dan rating_customer |
| GET | /reservasi | X-API-Key: antrean dengan filter status opsional |
| POST | /reservasi/{id}/assign | X-API-Key: id_manager, harga_disepakati, id_karyawan opsional, id_layanan untuk reservasi lama |
| POST | /reservasi/{id}/batal | X-API-Key: batalkan hanya antrean Menunggu |
| GET | /karyawan | X-API-Key: data karyawan |
| GET | /layanan/{id}/rekomendasi | X-API-Key: rekomendasi dan alternatif |
| GET/POST | /penugasan | X-API-Key: daftar atau tambah layanan; isi id_transaksi untuk menambah ke transaksi belum lunas |
| POST | /penugasan/{id}/selesai | X-API-Key: rating_customer opsional |
| POST | /penugasan/{id}/batal | X-API-Key: batal tanpa akumulasi/komisi |
| POST | /transaksi/{id}/bayar | X-API-Key: metode_pembayaran Tunai/QRIS/Debit/Transfer |
| GET | /employee/me | X-Employee-Key: profil, pekerjaan, dan komisi sendiri |
| POST | /employee/penugasan/{id}/selesai | X-Employee-Key: hanya pekerjaan sendiri |
| GET | /laporan/keuangan, /laporan/layanan, /laporan/karyawan | X-API-Key: start/end dalam YYYY-MM-DD |

Endpoint lama POST /customers dan POST /reservasi hanya untuk owner. PATCH status
reservasi hanya mendukung pembatalan Menunggu; Diproses/Selesai mengikuti aksi
penugasan/pembayaran. Error menggunakan `detail` dengan 401, 404, 409, atau 422;
503 menunjukkan konfigurasi akses owner belum tersedia.

## Struktur OOP dan pengujian

- `salon_pos/service.py`: use case serta validasi bisnis.
- `salon_pos/repository.py`: abstract repository dan implementasi PostgreSQL dengan locking/transaksi.
- `salon_pos/memory_repo.py`: implementasi demo/test dengan kontrak yang sama.
- `salon_pos/assignment.py`: perhitungan urutan kandidat tanpa database.
- `salon_pos/api.py` dan `client.py`: API serta client HTTP GUI.
- `views.py`, `booking_views.py`, `app.py`: halaman OOP, komponen tabel, dan navigasi per peran.
- `WORK_LOG.md`: hasil verifikasi dan referensi kelanjutan sesi.

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider
```

Tes PostgreSQL opsional membutuhkan `SALON_TEST_DATABASE_URL` yang menunjuk database
**uji**, dengan hak membuat schema. Tes membuat schema sementara dan membersihkannya;
jangan arahkan variabel ini ke produksi. Tes GUI membutuhkan Tk dan display Windows.
Tes memeriksa alur tiga tampilan, hak akses, rating, pembatalan, pembayaran,
perhitungan uang, transaksi atomik, serta penugasan bersamaan.

Gambar pada folder `assets/` berasal dari prototipe tampilan sebelumnya.
