# Log pekerjaan Salon POS

## Status terbaru 2026-11-28
Instruksi pengguna: "lanjut sampe semuanya terhubung". Alur utama sudah terhubung
pada tiga GUI desktop: customer -> owner -> karyawan -> pembayaran -> laporan.
Chat/konsultasi tetap ditunda sesuai permintaan sebelumnya.

## Acuan dan keputusan
- Dokumen bisnis: `Sistem Manageement Karyawan.docx`; jangan diubah.
- Owner menjalankan role Manager pada database yang sudah ada.
- Tetap memakai Tkinter + FastAPI + repository PostgreSQL; MemoryRepository hanya demo/test.
- Booking adalah permintaan kunjungan, belum jaminan slot. Satu booking satu layanan.
- Customer dapat memilih Booking (waktu mendatang) atau Walk-in (waktu server saat ini).
- Waktu salon UTC+07:00. Akumulasi nilai layanan berlanjut antarhari, tidak di-reset.
- Pemilihan karyawan: skill + tersedia, akumulasi terkecil, giliran terlama, ID.
- Tidak ada dependency aplikasi baru; memakai dependency requirements.txt yang sudah ada.

## Yang telah terhubung
- Customer: menu layanan/harga dasar, booking/onsite, nomor + kode akses rahasia,
  cek status penugasan/pembayaran, rating satu kali untuk pekerjaan selesai.
- Owner: antrean, pembatalan Menunggu, pilih booking -> harga -> rekomendasi karyawan
  -> penugasan otomatis/manual, selesaikan/batalkan pekerjaan, pembayaran, data
  karyawan/skill/ketersediaan, laporan bulanan keuangan dan performa.
- Karyawan: autentikasi kunci pribadi, pekerjaan dan riwayat milik sendiri,
  selesaikan pekerjaan, nilai layanan, komisi tercatat, komisi dari transaksi lunas.
- Komisi tercatat belum berarti sudah ditransfer menjadi gaji. Laporan setelah
  komisi belum menghitung biaya operasional lain.
- Halaman data aktif diperbarui setiap 5 detik. HTTP berjalan di worker, update
  widget tetap di thread Tk. Refresh tabel mempertahankan pilihan baris.

## Pengaman dan kompatibilitas
- Kunci owner: MANAGER_API_KEY / X-API-Key. Backend standar menolak akses owner
  ketika kunci belum diatur. Service injection tanpa kunci hanya untuk test lokal.
- Kunci karyawan: EMPLOYEE_API_KEYS di server adalah JSON ID -> kunci unik;
  client memakai EMPLOYEE_API_KEY / X-Employee-Key. ID ditentukan server dari kunci.
- Customer mengirim X-Booking-Token untuk status/rating; database hanya menyimpan hash.
- Endpoint master karyawan, rekomendasi, antrean, pekerjaan, laporan hanya owner.
- Penugasan memvalidasi manager/customer/reservasi/transaksi. Lock mencegah dua
  penugasan untuk booking yang sama; transaksi lunas/batal tidak bisa ditambah.
- Pembayaran menunggu semua pekerjaan selesai; transaksi kosong/batal ditolak.
- Membatalkan semua pekerjaan menutup transaksi dan antrean sebagai Batal.
- Rating hanya sekali, hanya pekerjaan selesai milik booking dengan kode yang benar.
- Uang memakai Decimal, validasi positif/finite/2 desimal; komisi demo membulatkan
  ROUND_HALF_UP sesuai PostgreSQL. Pembayaran dicatat dengan waktu_bayar.
- Laporan keuangan memakai tanggal pembayaran; transaksi lama tanpa waktu_bayar
  tetap memakai waktu_transaksi. Laporan layanan/kinerja memakai tanggal selesai.
- POST /customers dan /reservasi lama masih ada untuk owner. PATCH status antrean
  kini hanya untuk pembatalan Menunggu; status lain mengikuti aksi bisnis.
- Nomor HP lama belum dinormalisasi/digabungkan; kontak baru memakai +62.

## File utama dan migrasi
- app.py: navigasi tiga mode + prompt kunci; deteksi folder Tcl/Tk Windows dari sys.base_prefix.
- views.py: ApiPage async, DataTable, pekerjaan, karyawan, laporan.
- booking_views.py: form booking/onsite, status/rating, antrean owner, form penugasan.
- salon_pos/service.py, api.py, client.py, repository.py, memory_repo.py, demo.py.
- sql/patch_v3_booking.sql: id_layanan nullable pada reservasi untuk menjaga data lama.
- sql/patch_v4_connected.sql: token_hash, waktu_bayar, pemasangan trigger existing.
- Instalasi baru: DDL -> patch_trigger_rating -> patch_v2_guard -> v3 -> v4.
  Instalasi existing: hanya patch yang belum diterapkan; jangan restore backup ke data aktif.
- README.md sudah diperbarui menyeluruh, termasuk kunci demo, seluruh alur, endpoint,
  konfigurasi PostgreSQL, batas sistem, dan cara tes.

## Cara mencoba
Backend demo:
`.venv/Scripts/python.exe -m uvicorn salon_pos.demo:create_demo_app --factory`

Tiga terminal GUI:
- Customer: `.venv/Scripts/python.exe app.py --customer`
- Owner: `.venv/Scripts/python.exe app.py`, kunci `owner-demo`
- Karyawan: `.venv/Scripts/python.exe app.py --employee`, kunci `sari-demo` atau `dewi-demo`

Demo mempunyai dua layanan, karyawan Sari (1), Dewi (2), dan Owner/Manager (9).
Data demo hilang saat backend berhenti. Gunakan hanya untuk pengujian localhost.

## Verifikasi terakhir
- **49 tes lulus** bersama PostgreSQL, seluruh GUI, API, client HTTP, dan tes lama.
- Perintah: set SALON_TEST_DATABASE_URL ke cluster uji, lalu
  `.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider`.
- Cluster PostgreSQL 18.6 terisolasi: .venv/booking-pg-test, localhost:55439,
  user salon_test, database postgres. Tes membuat schema unik dan menghapusnya.
- Tes PostgreSQL memeriksa migrasi berulang, preservasi reservasi lama, rollback,
  booking/penugasan bersamaan, trigger komisi, rating, tanggal pembayaran, pembatalan.
- Tes GUI benar-benar mengoperasikan widget ketiga peran: onsite -> assign ->
  employee finish -> customer rating -> owner payment -> laporan.
- Uji HTTP server nyata terpisah pada port 58091 juga **lulus** melalui SalonApi,
  tanpa TestClient: onsite -> assign -> selesai -> rating -> bayar -> laporan.
- Server demo uji dan server PostgreSQL uji telah dihentikan. `git diff --check`
  bersih; CLI `app.py --help` mengenali mode customer dan employee.
- Peringatan tersisa: Starlette menyatakan TestClient httpx deprecated; aplikasi
  tetap berjalan. Tidak menambah httpx2 hanya untuk menghilangkan warning.
- Selama pengujian berulang, garbage collection Tk di worker sempat menimbulkan
  crash. Image Tk kini dilepas di destroy() pada thread GUI; fixture tk_gc
  memastikan interpreter Tk dari beberapa test difinalisasi pada thread utama.
  Run terakhir lulus tanpa warning/crash Tk.
- Belum melakukan review screenshot manual; verifikasi GUI melalui callback/widget.

## Database pengguna dan pekerjaan tersisa
- DATABASE_URL pengguna belum tersedia. Percobaan psql ke localhost:5432,
  db_salon_pos, user postgres berhenti dengan 'no password supplied'.
- Pengguna telah ditanya nama database/username via pertanyaan async; jangan meminta
  password dalam chat. Gunakan konfigurasi lokal DATABASE_URL ketika tersedia.
- Migrasi belum dijalankan terhadap database salon asli. Tidak ada data asli diubah.
- Yang sengaja belum termasuk: chat, aplikasi web/mobile, pengelolaan akun/password,
  jam buka/kapasitas slot, transfer/pencairan gaji, refactor entitas User/Karyawan
  lengkap sesuai diagram Word. Arsitektur OOP service/repository/GUI tetap dipakai.
- Jangan menimpa perubahan pengguna: cek git status sebelum melanjutkan. Banyak file
  implementasi belum di-commit, termasuk perubahan dari sesi booking sebelumnya.
- Langkah berikutnya bila diminta: konfigurasi database asli, terapkan patch yang
  kurang, verifikasi master data Manager/skill/layanan/karyawan, lalu uji manual.

## Lanjutan 28 November 2026: launcher database permanen
- Ditambahkan start_server.py: meminta koneksi PostgreSQL dan kunci tiap peran
  secara lokal, memakai getpass untuk rahasia, tidak menulis kredensial ke file.
- Konfigurasi DATABASE_URL/MANAGER_API_KEY/EMPLOYEE_API_KEYS yang sudah ada tetap
  dipakai. Kunci owner dan semua Stylist/Therapist wajib terisi dan berbeda.
- Default hanya membaca kesiapan lalu menjalankan uvicorn pada 127.0.0.1:8000.
  --check hanya memeriksa; --migrate secara eksplisit menerapkan empat patch.
- Pemeriksaan mencakup schema public, tabel dasar, kolom booking/pembayaran,
  trigger aktif, Manager, layanan, dan cakupan skill karyawan.
- Tidak membuat tabel dasar, master data, atau merestore backup secara otomatis.
  Patch disimpan satu per satu; kegagalan parsial dapat diulang dengan --migrate.
- README ditambah instruksi launcher. tests/test_start_server.py memverifikasi
  validasi akses, escaping password DSN, default read-only, penolakan tabel kosong,
  serta urutan migrasi eksplisit.
- Verifikasi: 54 tes lulus termasuk PostgreSQL dan GUI; satu warning deprecation
  TestClient yang sudah ada. CLI --help dan git diff --check juga lulus.
- Smoke test PostgreSQL nyata memakai database launcher_test_<uuid> pada cluster
  uji port 55439: skema tanpa patch ditolak, migrasi dua kali berhasil, master
  data terjaga, pemeriksaan akhir lulus. Database sementara telah dihapus dan
  cluster uji telah dihentikan.
- Database salon asli MASIH BELUM terhubung/diubah: DATABASE_URL dan PGPASSWORD
  tidak tersedia. Pertanyaan nama database/username belum dijawab. Langkah berikut:
  pengguna menjalankan start_server.py --check di terminal dan memasukkan password
  secara lokal; bila patch kurang, hentikan backend lalu gunakan --migrate --check.
  Setelah siap jalankan start_server.py dan GUI sesuai peran. Jangan minta password
  dalam chat. Chat/konsultasi tetap ditunda sesuai arahan pengguna.

## Lanjutan 30 November 2026: verifikasi kredensial lokal
- Pengguna memberikan kredensial untuk melanjutkan koneksi. Rahasia tidak disimpan
  dalam file proyek, konfigurasi, atau log ini.
- Service postgresql-x64-18 terkonfirmasi Running. Server 127.0.0.1:5432 merespons,
  tetapi autentikasi user postgres ditolak (password authentication failed), baik
  untuk tujuan db_salon_pos maupun database administratif postgres. Keberadaan
  db_salon_pos belum dapat dipastikan karena autentikasi gagal lebih dahulu.
- Tidak ada migrasi, perubahan data asli, reset password, atau perubahan aturan
  autentikasi dilakukan. Pengguna ditanya apakah username berbeda atau ingin reset.
- Launcher sekarang membedakan password ditolak/kosong, database tidak ditemukan,
  server tidak terjangkau, dan hak akses kurang tanpa mencetak error mentah/DSN.
- Verifikasi terarah: 11 tes launcher lulus; git diff --check lulus. Tes alur GUI
  dan PostgreSQL tidak diulang karena perubahan hanya pesan kegagalan launcher.
- Langkah berikutnya: gunakan username/kredensial yang benar atau lakukan reset
  lokal setelah pengguna meminta reset. Setelah koneksi berhasil, periksa skema
  serta trigger yang sudah ada sebelum menerapkan patch ke database asli.
