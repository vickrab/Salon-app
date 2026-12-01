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

## Reset password PostgreSQL lokal, 30 November 2026
- Sesuai instruksi pengguna, password role postgres direset ke password yang
  sebelumnya dipilih pengguna. Nilai rahasia tidak disimpan di repository.
- Service memakai H:/Postgres/data; aturan aktif sebelumnya scram-sha-256.
- Reset memakai aturan sementara hanya untuk database postgres/user postgres
  dari 127.0.0.1/32. File pg_hba.conf dipulihkan byte-for-byte dalam finally.
- Login dengan password setelah pemulihan berhasil. Tidak ada tabel/data diubah.
- Server hanya memiliki database postgres dan dvdrental (selain template).
  db_salon_pos BELUM ADA; kendala berikutnya adalah menyiapkan database salon,
  tabel dan master data, bukan lagi password. Jangan mengubah database dvdrental.
- README diperbarui dengan petunjuk password lokal, Git Bash vs PowerShell,
  autentikasi scram, dan kondisi database. Belum commit/push perubahan dokumentasi.

## Integrasi berdasarkan struktur proyek dan backup, 30 November 2026
- Membaca ulang struktur sumber, alur GUI/HTTP/service/repository, SQL backup/DDL/
  patch, client, launcher, serta pengujian. Menggunakan komponen yang sudah ada;
  tidak menambahkan backend, GUI, atau model database pengganti.
- Alur produksi: SalonApp -> booking_views/views -> SalonApi -> FastAPI ->
  SalonService -> PostgresRepository -> tabel dan trigger PostgreSQL.
- db_salon_pos kini SUDAH ADA pada 127.0.0.1:5432. Dibuat hanya setelah query
  memastikan nama itu belum ada. Restore backup_db_salon_pos.sql memakai psql
  --single-transaction dan ON_ERROR_STOP=1, bukan DDL kosong atau data demo.
- Empat patch diterapkan lewat prepare_database yang sudah tersedia. Perbandingan
  sebelum/sesudah membuktikan data karyawan/akumulasi/komisi dan transaksi lama
  tidak berubah. Database dvdrental tidak disentuh.
- Master nyata: Budi (Manager), ID 1; Siska, ID 2; Rina, ID 3. Kedua Stylist
  komisi 35%, skill Hair Coloring. Layanan ID 1 Full Hair Coloring Rp350.000.
  Satu transaksi lama lunas dan satu penugasan Rina tetap terjaga.
- README kini menjelaskan peta komponen, restore dari backup pada komputer baru,
  perbedaan DDL kosong vs dump, perintah Git Bash, dan kunci untuk ID 2/3 yang benar.
  Pesan launcher untuk database hilang mengarah ke petunjuk backup yang tersedia.
- Ditambah tests/test_backup_postgres.py. Psql memulihkan dump ke schema uji unik
  pada cluster TERPISAH port 55439, ownership disesuaikan hanya dalam salinan uji.
  Pengujian mencakup data historis, booking->assign->employee finish->rating->bayar,
  laporan, perhitungan komisi 35%, akumulasi lintas pekerjaan, giliran berikutnya,
  serta ketiga GUI dengan data asli backup. Schema uji dibersihkan otomatis.
- Hasil seluruh suite: 62 passed, satu warning deprecation TestClient yang sudah
  ada. Smoke HTTP server uvicorn nyata dengan database kerja juga lulus: menu,
  staff/antrean/laporan owner, history Rina, serta penolakan akses tanpa kunci.
  Smoke terhadap database kerja hanya membaca; tidak menyimpan booking percobaan.
- Server HTTP sementara dihentikan. Untuk memakai aplikasi, jalankan
  ./.venv/Scripts/python.exe start_server.py dari Git Bash, masukkan password lokal
  serta kunci owner/Siska/Rina; buka app.py sesuai peran di terminal lain.
- Password tidak ditulis ke file proyek. Perubahan sesi ini belum commit/push.
  Chat tetap ditunda; belum melakukan penilaian tampilan melalui screenshot.

## Perbaikan GUI Not Responding, 30 November 2026
- Keluhan pengguna direproduksi dengan jendela benar-benar tampil (tidak withdraw).
  Widget selesai dibuat ~0,81 detik, tetapi timer 100 ms tidak pernah diproses;
  faulthandler berhenti di Tk mainloop setelah 12 detik. Tk polos tetap responsif.
- Pengujian isolasi: tanpa styling khusus, GUI normal; mengganti hanya salah satu
  layout gambar sidebar/kartu masih hang; mengganti keduanya dengan ttk standar
  membuat timer dan penutupan jendela berjalan. Masalah berada pada rendering
  elemen PhotoImage yang diregangkan di Tk Windows pada laptop ini.
- app.py kini memakai background/state map Nav.TButton dan Card.TFrame standar,
  mempertahankan warna dan tata letak. Menghapus generator sudut bundar berbasis
  PhotoImage beserta resource/cleanup yang tidak dibutuhkan lagi.
- Ditambah tests/test_gui_startup.py: proses terpisah untuk tiap peran, jendela
  tampil, timer berjalan, navigasi halaman, resize, lalu keluar. Regresi owner
  terbukti gagal (timeout 10 detik) SEBELUM perbaikan; ketiga peran lulus setelahnya.
  Tes lama yang memakai withdraw sebelumnya tidak menangkap hang rendering ini.
- Pengukuran dengan backend TestClient dan PostgreSQL kerja, hanya membaca:
  owner widget siap 0,138 s, employee 0,111 s, customer 0,134 s (tidak termasuk import).
  Timer 100 ms diproses dengan gap maksimum ~0,109-0,143 s; tidak ada error callback.
- Run suite pertama: 64 passed, satu kegagalan sementara membaca init.tcl saat
  membuat interpreter. Tes gagal itu lulus saat dijalankan sendiri. Run suite
  penuh berikutnya: 65 passed, satu warning TestClient deprecated yang sudah ada.
- README ditambah instruksi restart GUI. Pengguna perlu menutup proses GUI lama
  dan menjalankan ulang app.py; backend tidak perlu restart untuk perubahan ini.
- Tidak mengubah data database atau menghentikan proses GUI/backend milik pengguna.
  Tidak menemukan proses regression test macet yang tertinggal. Belum commit/push.

## Penyegaran tampilan dan login di dalam GUI
- Warna baru: sidebar biru gelap, tombol utama teal, latar terang, tombol pembatalan
  rose, ringkasan hijau lembut. Font Segoe UI, ukuran/spacing input dan tombol,
  header tabel, pilihan baris, scrollbar, serta tab laporan diseragamkan lewat ttk.
- Form booking menjadi dua kolom dengan catatan selebar form; toolbar antrean
  memisahkan filter/reload dan aksi. Status booking memiliki baris pencarian
  nomor/kode akses. Header halaman memiliki keterangan; tombol utama lebih jelas.
- Mempertahankan renderer ttk standar, tanpa PhotoImage/elemen gambar custom.
- Permintaan tambahan pengguna: login berada di jendela utama, bukan popup.
  simpledialog dihapus. LoginPage memakai ApiPage dan SalonApi yang sudah ada;
  memeriksa kunci lewat /karyawan (owner) atau /employee/me (karyawan) secara async.
- Menu dan halaman peran dibuat setelah autentikasi berhasil. Input disamarkan;
  error muncul inline dan dapat dicoba ulang. Enter atau tombol Masuk mengirim
  login. Kunci dari environment hanya mengisi form untuk dikonfirmasi. Customer
  tetap langsung membuka booking; tidak menambahkan sistem akun/password baru.
- tests/test_login_gui.py memeriksa form tampil tanpa Toplevel, kunci kosong,
  kunci salah, retry benar, serta akses halaman sesuai peran. Helper settle GUI
  diperluas agar menunggu request login sebelum halaman kerja dibuat.
- Uji tata letak runtime: kontrol owner/employee/customer muat di area halaman
  pada 1000x700 dan 1140x780. Pengujian startup dengan jendela terlihat tetap lulus.
- Seluruh suite: 67 passed, satu warning TestClient deprecated yang sudah ada.
  Tes PostgreSQL memakai cluster uji port 55439, bukan database kerja. Tidak ada
  perubahan skema/data pada sesi tampilan/login ini. git diff --check lulus.
- README ditambah petunjuk login terintegrasi. Untuk melihat perubahan, tutup
  GUI lama dan buka kembali app.py sesuai peran; backend tidak perlu restart.
- Perubahan masih lokal di branch uat, belum commit/push. Belum review screenshot
  manual; verifikasi melalui widget, bounds layout, dan event loop jendela terlihat.

## Sedang dikerjakan: akun username/password dan satu aplikasi
- Arahan terbaru: mengganti login kunci akses dengan username/password; app.py
  dibuka tanpa argumen pemilihan peran. Backend menentukan owner/employee/customer.
- Rencana implementasi: patch akun + sesi pada database yang sama, hash password,
  Bearer session untuk GUI, setup akun owner/staff sekali melalui launcher,
  pendaftaran customer pada login GUI, serta petunjuk command terbaru di README.
- Tetap menggunakan service/repository, FastAPI, SalonApi, dan halaman GUI yang ada.
  Kompatibilitas endpoint key lama dipertahankan untuk caller/test sebelumnya.
- Status bagian ini BELUM selesai; perbarui hasil implementasi dan pengujian di
  bawah sebelum menyatakan selesai. Jangan menulis password pengguna ke repository.

## Selesai: akun username/password dan satu aplikasi
- app.py sekarang membuka satu form username/password tanpa argumen CLI peran.
  Role dari hasil login backend memilih halaman owner/employee/customer. Parameter
  constructor customer/employee masih dipakai test internal yang menginjeksi API,
  bukan sebagai jalur pemilihan peran pada command pengguna.
- LoginPage mengganti input kunci dengan username/password; ada pendaftaran customer
  dengan konfirmasi password dan tombol Keluar akun. Logout mencabut sesi pada
  backend, membersihkan token client, lalu kembali ke form di jendela yang sama.
- salon_pos/auth.py memakai PBKDF2-HMAC-SHA256 600.000 iterasi, salt acak, compare
  constant-time, username lowercase tervalidasi, dan password 8-128 karakter saat
  membuat akun. Token acak 32 byte di-hash SHA256, masa berlaku 12 jam.
- Patch v5 menambah app_users/app_sessions tanpa mengubah tabel salon. Postgres
  dan MemoryRepository mengimplementasikan kontrak akun/sesi yang sama.
- API baru /auth/login, /auth/register, /auth/me, /auth/logout. Pendaftaran publik
  hanya role customer (field role dari client ditolak). Role diperiksa di backend
  untuk owner dan karyawan; ID karyawan berasal dari akun, bukan input GUI.
  Limiter lima kegagalan login per alamat client/menit pada satu proses server.
- Endpoint kunci lama masih kompatibel; launcher/GUI baru tidak meminta kunci.
  Bearer session yang salah peran tetap ditolak meskipun header kunci lama ikut ada.
- start_server.py kini menyiapkan akun owner dan setiap Stylist/Therapist yang
  belum memiliki akun. Setup username/password/konfirmasi hanya sekali. Username
  default dari data kerja: owner, siska (ID 2), rina (ID 3). Password dipilih pengguna
  di terminal saat setup; tidak ada password default untuk akun database kerja.
- Migrasi v5 SUDAH diterapkan ke database kerja db_salon_pos. Snapshot jumlah data
  seluruh tabel salon dan nilai akumulasi/komisi sama sebelum/sesudah migrasi.
  app_users masih kosong: pengguna perlu membuat akun saat menjalankan launcher
  terbaru. Tidak membuat akun percobaan atau memilih password aplikasi atas nama
  pengguna pada database kerja.
- Tes baru mencakup salt/hash, password salah, role, pendaftaran tanpa eskalasi,
  duplicate username/ID karyawan, expiry, logout/revocation, limiter, setup sekali,
  login tiga peran/pendaftaran/logout lewat satu GUI. PostgreSQL memeriksa akun dan
  sesi terbaca melalui koneksi baru serta pencabutan token.
- Hasil penuh: 74 passed, satu warning TestClient deprecated yang sudah ada,
  durasi 86,91 detik. Login/daftar muat di 1000x700 tanpa menimpa keterangan halaman.
  git diff --check lulus. Tidak melakukan review screenshot manual.
- README ditulis ulang sesuai alur final. Command Git Bash pertama kali:
  1) hentikan backend lama (Ctrl+C), jalankan
     ./.venv/Scripts/python.exe start_server.py --migrate
  2) masukkan koneksi DB lalu buat akun/password aplikasi saat diminta
  3) terminal baru: ./.venv/Scripts/python.exe app.py
  Berikutnya backend cukup start_server.py, GUI tetap app.py tanpa argumen.
- Demo menyediakan owner/sari/dewi/customer dengan password khusus demo yang
  didokumentasikan di README; data demo tidak sama dengan akun database kerja.
- Seluruh perubahan terbaru masih lokal di branch uat, belum commit/push.
  Reset/lupa password aplikasi dan deployment internet belum diimplementasikan.

## Sedang disesuaikan: seluruh setup akun melalui GUI, customer tanpa akun
- Arahan terbaru menggantikan alur sebelumnya: tidak ada setup owner/karyawan di
  CLI. GUI harus menawarkan owner pertama jika belum ada, lalu owner membuat akun
  karyawan dari ruang kerjanya. Customer dicatat dengan nama/HP saat datang.
- Sudah menghubungkan endpoint setup status/owner lokal dan endpoint akun karyawan
  khusus sesi owner, menghapus pendaftaran customer, serta menghapus setup akun
  CLI. Pembuatan owner pertama diserialisasi dalam transaksi database.
- GUI sedang diverifikasi: LoginPage otomatis memilih pembuatan owner pertama
  atau login; owner punya Akun karyawan dan Customer datang. Data staf/akun memakai
  repository dan database yang sama. Password tetap di-hash.
- Belum menyatakan bagian ini selesai: tes dan README masih perlu disesuaikan.

## Implementasi alur GUI tanpa akun customer
- Launcher kini hanya meminta koneksi PostgreSQL, memeriksa/memigrasi database,
  dan menjalankan backend. setup_accounts serta prompt password akun CLI dihapus.
- LoginPage meminta GET /auth/setup-status. Jika belum ada owner, tampil form owner
  pertama dengan konfirmasi password. Jika sudah ada, tampil login biasa; tombol
  Periksa koneksi memuat ulang status. Pendaftaran customer tidak lagi tersedia.
- POST /auth/setup-owner hanya menerima aplikasi lokal (127.0.0.1/::1), menolak
  Origin browser, dan memakai transaksi LOCK TABLE app_users untuk menutup race
  dua pembuatan owner pertama. Pemanggilan ulang setelah owner ada ditolak.
- Menu Akun karyawan milik owner memakai GET/POST /accounts/employees, wajib sesi
  owner (kunci legacy tidak cukup). Form memilih data Stylist/Therapist yang sudah
  ada, membuat username/password/konfirmasi, dan menampilkan akun yang tersimpan.
  FK dan unique id_karyawan mencegah akun tertukar atau dua akun untuk satu staf.
- Menu Customer datang hanya meminta nama dan HP, plus catatan opsional. Tidak ada
  pilihan layanan/jadwal/login customer. POST /arrivals (owner) menyimpan customer
  serta antrean Walk-in dengan id_layanan NULL. Saat antrean diproses, AssignmentForm
  yang sudah ada memilih layanan dan mengisinya saat penugasan.
- Validasi nama/HP/catatan dibagi lewat SalonService._customer_input agar booking
  lama dan kedatangan onsite memakai aturan normalisasi +62 yang sama. Repository
  create_booking yang sudah ada menjaga transaksi dan mencegah Walk-in ganda.
- /auth/register dihapus. AuthService hanya membuat/login akun owner atau employee;
  sesi akun customer lama juga ditolak tanpa menghapus record lama jika ada.
- Database kerja saat diperiksa memiliki 1 owner dan 2 employee dari setup CLI
  sebelumnya. Akun tersebut DIPERTAHANKAN; pada laptop pengguna login biasa muncul.
  Jangan menghapus akun/data untuk memaksa form owner pertama. Tidak ada data kerja
  atau password pengguna yang diubah pada sesi ini.
- Tes baru memakai schema PostgreSQL terisolasi: seluruh setup GUI -> akun owner,
  akun Siska -> customer tanpa layanan/akun -> logout -> login Siska; data dibaca
  dari koneksi baru. Penugasan kemudian memilih layanan dan tersimpan juga.
- Race dua owner pertama diuji pada Memory dan PostgreSQL; hanya satu berhasil.
  Juga menguji penolakan setup remote/Origin, eskalasi peran, akun customer lama,
  data kontak tanpa layanan, duplicate Walk-in, dan tidak adanya prompt akun CLI.
- README diperbarui dengan dua command (backend lalu app.py), alur owner pertama,
  pengelolaan akun karyawan, customer tanpa akun, dan kondisi akun yang sudah ada.
- Tes sebelum penyederhanaan intake: 77 passed. Tes terarah setelah intake hanya
  nama/HP: 12 passed. Suite penuh terakhir masih berjalan; isi hasil akhir di bawah.

## Hasil akhir alur GUI tanpa akun customer
- Implementasi selesai: backend tidak meminta setup akun CLI; owner pertama,
  akun login karyawan, serta pencatatan customer datang semuanya melalui GUI.
- Suite penuh terakhir: 77 passed, 1 failed dari total 78, durasi 134,49 detik.
  Kegagalan ada pada inisialisasi interpreter Tk di test_connected_gui: Tcl sempat
  gagal membaca icons.tcl. File terbukti ada. Menjalankan ulang test itu sendiri
  lulus (1 passed, 6,71 detik). Ini error lingkungan Tk sporadis yang pernah muncul
  sebelumnya, bukan kegagalan assert alur akun/data. Jangan mengklaim run penuh
  terakhir langsung hijau. Warning TestClient deprecated yang sama masih ada.
- Seluruh tes alur baru, PostgreSQL, setup owner serentak, login, hak akses,
  customer tanpa akun/layanan awal, dan penugasan berikutnya lulus pada run penuh.
- git diff --check dan compileall lulus. Password database tidak ditemukan dalam
  file proyek yang akan di-commit. Belum ada review screenshot manual.
- Tidak membuat/menghapus akun percobaan atau customer pada database kerja.
  Tes PostgreSQL memakai schema sementara pada cluster uji port 55439 dan
  membersihkannya. Akun kerja lama 1 owner + 2 employee tetap dipertahankan.
- Petunjuk pengguna: tutup GUI lama dan hentikan backend lama dengan Ctrl+C.
  Terminal backend: ./.venv/Scripts/python.exe start_server.py
  Terminal GUI: ./.venv/Scripts/python.exe app.py
  Login memakai akun lama yang sudah tersimpan; pada database baru yang belum
  punya owner, GUI otomatis menawarkan pembuatan owner. Buka Akun karyawan untuk
  akun staf, Customer datang untuk input nama/HP. Tidak ada pendaftaran customer.
- Perubahan terbaru tetap lokal di branch uat, belum commit/push ke GitHub.

## Alur baru Live / Dashboard / Management (30 November 2026)
- Permintaan terbaru mengganti navigasi owner menjadi Live, Dashboard, Management.
  Live hanya untuk owner/manager; karyawan tetap melihat pekerjaan dan komisinya.
  README tidak diubah dalam pengerjaan ini (perubahan README yang sudah ada berasal
  dari pekerjaan sebelumnya).
- Registrasi: nama wajib, telepon opsional (NULL, bukan nomor palsu/shared customer),
  layanan dan harga dari database. Confirm memberi satu kandidat sesuai skill,
  tersedia, akumulasi terkecil. Ya mengunci ulang kandidat di PostgreSQL sebelum
  membuat kunjungan/transaksi/penugasan; stale recommendation ditolak tanpa data orphan.
  Cancel hanya mereset preview. Unhandle mencatat reservasi Batal + unhandled=true.
- Ongoing menampilkan kartu customer, layanan, staf, harga; popup pembayaran memilih
  QRIS/Debit/Cash. Konfirmasi menyimpan pembayaran sekali. Rating/feedback per layanan
  muncul di popup sama; Submit menyelesaikan tugas, komisi, rating, status tersedia.
  Popup boleh ditutup setelah bayar lalu dilanjutkan dari Ongoing, tanpa bayar ulang.
- Dashboard enam panel dark (pemasukan harian, layanan terbanyak, nilai staf, rating
  staf, unhandled, total pemasukan), filter periode by click, setiap panel diperbesar.
  Transaksi lama tanpa waktu_bayar memakai waktu_transaksi seperti laporan lama.
- Management: dua tab Customer/Karyawan, search nama, klik hasil untuk history layanan,
  harga, customer/staf, rating, feedback, tanggal/status. Pembuatan akun staf/manager
  dipindah ke tombol dalam tab Karyawan. Role manager didukung autentikasi dan DB.
- Menghapus GUI penugasan, antrean, laporan/tabel staf owner lama yang tergantikan.
  Tombol selesaikan dari GUI karyawan dihapus supaya staf tidak bebas sebelum checkout.
  Endpoint lama tetap tersedia untuk data/integrasi lama; tugas Live tidak bisa
  diselesaikan/dibatalkan lewat endpoint lama.
- Migrasi baru sql/patch_v6_live.sql: nullable no_hp, unhandled, feedback, flag live,
  checkout_selesai, role manager. PATCHES/readiness launcher diperbarui.
- Tes backend baru lulus di memory dan PostgreSQL restore termasuk race konfirmasi.
  Run penuh sementara: 75 lulus / 8 gagal; semua 8 berasal dari helper settle test
  yang salah menganggap metode Tk.busy sebagai request aktif. Helper diperbaiki;
  sedang menjalankan ulang tes GUI dan PostgreSQL. Belum migrasi database kerja.
- Belum commit/push. Cluster uji port 55439 sedang hidup selama verifikasi.

## Verifikasi akhir Live / Dashboard / Management
- Suite utama: 84 passed (124,75 detik). Setelah pengetatan akses manager dan
  pemeriksaan ukuran panel, tes terarah tambahan: 6 passed (28,07 detik), mencakup
  GUI memory/PostgreSQL, search history kedua tab, semua staf sibuk -> Unhandle,
  metode pembayaran, serta dua pembayaran/penutupan serentak (komisi tidak ganda).
- GUI owner berisi tepat Live, Dashboard, Management; manager hanya Live; employee
  hanya Pekerjaan & komisi. Setup manager lewat tombol Buat akun staf di Management
  -> Karyawan, memilih profil dengan role Manager. Sidebar akun/penugasan lama dihapus.
- Keenam panel diuji dapat diperbesar dan tetap berada dalam area pada ukuran minimum
  1000x700. Popup bayar diuji tutup/buka lagi setelah pembayaran, feedback opsional,
  dan kunjungan hilang setelah Submit. Scrollbar tersedia untuk daftar/chart panjang.
- Migrasi v6 SUDAH diterapkan ke database kerja db_salon_pos. Jumlah sebelum/sesudah
  tetap: customer 1, karyawan 3, transaksi 1, pekerjaan 1, akun 3. Tidak membuat akun
  atau transaksi uji di database kerja. prepare_database readiness dan trigger OK.
- Total Dashboard aktual dicek terhadap SUM(total_tagihan)/COUNT transaksi Lunas:
  Rp350.000 dari 1 transaksi, cocok. Data historis yang belum punya waktu_bayar
  memakai tanggal transaksi, tanpa mengubah baris lama.
- compileall, git diff --check, dan pemeriksaan tidak ada password database pada kode,
  tes, README/log lulus. README tidak diedit pada pekerjaan alur baru ini.
- Pemeriksaan visual melalui Computer Use tidak tersedia: native pipe helper Windows
  tidak ditemukan. Tes menggunakan jendela Tk nyata, callback, resize, posisi panel,
  login/logout dan API PostgreSQL. Belum ada penilaian screenshot manual.
- QRIS/Debit/Cash merupakan pencatatan pembayaran yang dikonfirmasi operator; belum
  integrasi payment gateway. Endpoint booking lama masih kompatibel, data lama tidak
  dihapus. Menu owner lama sudah digantikan oleh alur Live.
- Tutup GUI/backend lama, kemudian di Git Bash terminal 1:
  ./.venv/Scripts/python.exe start_server.py
  Terminal 2: ./.venv/Scripts/python.exe app.py
  Gunakan akun yang sudah ada. Migrasi v6 database kerja sudah selesai.
- Perubahan masih lokal di branch uat, belum commit/push.
- Cluster uji PostgreSQL port 55439 sudah dihentikan setelah verifikasi. Service database kerja tetap berjalan.

## Email opsional dan identitas customer (30 November 2026)
- Menambah Email (opsional) pada Live/Registrasi, validasi format/panjang, pengiriman
  preview/confirm, penyimpanan pada customers.email yang sudah ada, serta kolom email
  di Management. Form menjadi dua kolom supaya tombol tetap terlihat.
- Identitas customer = nama + email + telepon. Nama/email dibandingkan tanpa beda
  huruf besar/kecil dan spasi pinggir; nomor Indonesia diseragamkan ke +62. Nilai
  kontak kosong dianggap sama. Nama sama tanpa kedua kontak juga memakai ID sama.
  Jika salah satu dari ketiganya berbeda, dianggap identitas berbeda.
- Repository PostgreSQL menggunakan satu upsert identitas untuk Live, booking lama,
  dan find_or_create_customer. Index unik mencegah ID ganda pada input serentak.
  MemoryRepository mengikuti aturan yang sama. README tidak diubah.
- Migrasi baru v7 mengganti aturan nomor telepon unik dengan identitas gabungan.
  Percobaan migrasi pertama pada database kerja menemukan data duplikat dan rollback
  sepenuhnya. Tidak ada data dihapus. Migrasi kemudian diperbaiki untuk menyimpan
  duplikat lama sebagai alias (merged_into), mengalihkan relasi reservasi/transaksi
  ke ID tertua, serta menampilkan satu customer utama di Management. Baris lama,
  profil salon, serta semua pekerjaan/transaksi tetap dipertahankan.
- Suite utama sebelum penanganan alias: 87 passed, 1 skipped (lingkungan GUI).
  Verifikasi terarah migrasi duplikat, idempotensi, input serentak, dua kunjungan
  selesai dengan satu ID/history, serta GUI sedang berjalan.
- Verifikasi akhir terarah: 9 passed, mencakup GUI yang sebelumnya terlewati,
  pencocokan dua kunjungan dalam satu history, concurrency, serta migrasi duplikat
  dua kali tanpa perubahan data/history. compileall dan git diff --check lulus.
- Migrasi v7 database kerja SUDAH berhasil: 4 baris fisik dipertahankan sebagai
  2 customer utama + 2 alias lama. Seluruh ID asli, pekerjaan, transaksi dan total
  tagihan tidak berubah; relasi history duplikat sekarang memakai customer utama.
  Tidak membuat customer/transaksi percobaan di database kerja.
- Restart backend dan GUI agar kode baru dipakai. Belum commit/push; README tidak
  diubah. Perhatian: nama sama dengan email/telepon sama-sama kosong dianggap satu
  identitas; perbedaan salah satu data dianggap customer berbeda sesuai aturan ini.

## Tampilan karyawan Income / Feedback (30 November 2026)
- Mengganti menu Pekerjaan & komisi dengan Income dan Feedback, hanya pada akun
  karyawan. Menu owner/manager tetap sama. ActiveJobsPage lama dihapus.
- Income memakai kartu komisi bergaya dompet digital: total komisi tercatat dari
  pekerjaan selesai, rincian transaksi lunas/belum lunas, serta log pekerjaan
  berkelompok tanggal, terbaru dahulu, jam, layanan/customer/harga/status dan komisi.
  Filter semua/hari ini/7 hari/30 hari dan metrik periode tersedia. Nominal utama
  adalah akumulasi komisi, bukan saldo penarikan/transfer ke rekening.
- Feedback menampilkan rata-rata numerik dan bintang (bintang ringkasan dibulatkan),
  jumlah penilaian, tabel feedback/layanan/harga/rating/tanggal, serta area baca penuh
  yang bisa discroll untuk feedback panjang. Rating kosong tidak dihitung sebagai 0.
- Keduanya memakai endpoint /employee/me yang sudah membatasi data berdasarkan sesi.
  Tidak ada endpoint/migrasi DB/dependency baru. Halaman terlihat diperbarui otomatis
  setiap 5 detik lewat timer aplikasi lama; request tetap di worker agar GUI responsif.
  Timestamp update terlihat; refresh tanpa perubahan tidak membangun ulang daftar.
- Tes awal: 9 passed, mencakup UI/login, komisi masuk otomatis setelah checkout owner,
  pekerjaan berjalan belum menambah komisi, filter/sort tanggal, feedback opsional,
  feedback panjang, ukuran minimum, pembaruan ulasan otomatis, dan isolasi karyawan.
  Verifikasi PostgreSQL/restored backup serta regresi alur lama sedang berjalan.
- Pesan pengguna terpotong setelah 'karna ada'; pertanyaan tambahan dikirim secara
  opsional sambil menyelesaikan kebutuhan yang sudah jelas. README tidak diubah.

## Feedback panjang dan Shift karyawan (30 November 2026)
- Regresi Income/Feedback sebelumnya: 23 passed, termasuk PostgreSQL hasil restore.
- Feedback memakai preview 120 karakter, tombol Lihat lengkap membuka teks penuh
  readonly yang dapat discroll; ukuran minimum dan font Segoe UI tetap mengikuti app.
- Menu ketiga karyawan: Shift. Form tanggal, pengajuan libur, dan history pribadi.
  API memakai ID dari sesi, menolak ID titipan; H-7 mengikuti tanggal Asia/Jakarta.
- Batas sementara 2 karyawan/hari mengikuti kalimat terakhir pengguna; pertanyaan
  klarifikasi dikirim karena kalimat sebelumnya bisa berarti maksimal 1/hari.
  Pengajuan ketiga ditolak dengan popup untuk mengganti hari. Duplikat juga ditolak.
- Patch v8 menambah karyawan_libur tanpa mengubah data lama. Count/insert diserialkan
  dalam transaksi PostgreSQL; memory repo memakai lock yang sudah ada.
  Kandidat Live/penugasan mengecualikan karyawan yang libur pada hari tersebut.
- Pengujian baru API, GUI, concurrency dan regresi sedang berjalan. Patch v8 belum
  diterapkan ke database kerja pada checkpoint ini. README tidak diubah pada tugas ini.
- Tes terarah awal: 19 passed; 2 kegagalan diperbaiki: fixture PostgreSQL kurang
  kolom kontak wajib, dan tabel Feedback terlalu pendek pada 1000x700. Header rating
  kini sejajar, area preview lebih ringkas. Suite penuh sedang memverifikasi perbaikan.
- Preflight database kerja: koneksi berhasil, 3 akun tetap tersedia, tabel libur
  belum ada. Tidak ada data akun/customer/transaksi yang diubah pada preflight.
- Verifikasi akhir: suite penuh 95 passed + 1 gagal saat init Tk membaca init.tcl
  (gangguan lingkungan Windows, sebelum widget/fitur dijalankan). Ulang tes tersebut
  bersama seluruh tes libur dan responsivitas GUI: 8 passed. Tidak ada perubahan kode
  aplikasi untuk menyembunyikan kegagalan lingkungan tersebut.
- Tes mencakup dialog feedback penuh/readonly, preview singkat, tombol expand nonaktif
  untuk teks pendek, layout minimum 1000x700, sesi akun, H-7, tanggal invalid, duplikat,
  kuota/concurrency memory+Postgres, dan pengecualian kandidat/penugasan saat libur.
- Patch v8 SUDAH diterapkan pada db_salon_pos. Readiness launcher lulus; tabel libur
  masih kosong, tanpa data percobaan pada DB kerja. Tidak mengubah akun/customer/
  transaksi lama. Server PostgreSQL pengujian port 55439 sudah dihentikan; service
  PostgreSQL utama tetap berjalan. compileall dan git diff --check lulus.
- Jalankan ulang backend: ./.venv/Scripts/python.exe start_server.py
  Terminal kedua: ./.venv/Scripts/python.exe app.py
  Login akun karyawan -> Income / Feedback / Shift. Pengajuan langsung tercatat bila
  memenuhi aturan, tanpa alur persetujuan owner tambahan.
- Belum commit/push. Tampilan diperiksa via tes widget/resize/callback, belum review
  screenshot manual. Kuota tetap asumsi maksimal 2 per hari (pengajuan ketiga ditolak)
  sampai ada koreksi pengguna. README tidak diedit pada pekerjaan ini.

## Revamp UI Python + panduan + grafik owner (30 November 2026)
- UI/UX Pro Max resmi terpasang di C:/Users/vickr/.codex/skills/ui-ux-pro-max;
  Playwright CLI 0.1.25 terpasang global, skill di C:/Users/vickr/.agents/skills/playwright-cli.
  Skill dibaca, dua pencarian desain digunakan sebagai referensi; pola landing page
  tidak diterapkan. Tkinter tetap dipakai; tidak memigrasikan frontend ke web.
- Theme dipusatkan di ui_theme.py: krem/hijau, Georgia + Segoe UI, fokus keyboard,
  font/form/tabel konsisten, label tombol Indonesia, nominal format Indonesia.
- Form akun: pilih staf pada tabel Management, lalu buat akun tanpa dropdown
  Karyawan lagi. ID otomatis mengikuti staf terpilih; akun ganda tetap ditolak.
- Dashboard: KPI, garis pemasukan, donat komposisi layanan, batang nilai layanan,
  plot titik rating 1-5. Detail menyertakan tabel. Scroll menghindari grafik terpotong.
  Tanggal kosong di tengah data diisi nol; nilai rating kosong tidak digambar sebagai nol.
- requirements-visual.txt dan tools/capture_ui.py ditambahkan. Screenshot dari jendela
  asli memakai API in-memory + data sintetis; tidak menyentuh database salon.
  Computer Use helper unavailable (native pipe os error 2), sehingga capture jendela
  milik proses tes memakai Pillow. Screenshot sudah diinspeksi dan tata letak diperbaiki.
- README ditulis ulang: menjalankan app, demo, instalasi DB, workflow owner/karyawan,
  aturan customer/libur/komisi, troubleshooting, pengujian, batas fitur, screenshot.
  docs/design.md dan galeri UI menjelaskan cakupan Playwright hanya untuk dokumentasi.
- Checkpoint: suite regresi sedang berjalan; visual capture final dan pemeriksaan
  Playwright galeri belum selesai. PostgreSQL TEST port 55439 sedang berjalan.

## Verifikasi dashboard owner (1 Desember 2026)
- Variasi grafik tersedia: garis pemasukan harian, donat komposisi layanan,
  batang perbandingan nilai layanan karyawan, titik rating skala 1-5, dan kartu angka.
- Screenshot dashboard dan performa diperiksa; panduan tersedia di README.
- Tes Detail memastikan seluruh jenis layanan tetap ada di tabel meskipun donat
  menggabungkan kategori menjadi Lainnya. Tes juga memeriksa ukuran 1000x700,
  tanggal kosong, nilai nol, rating kosong, kontras warna, dan format rupiah.
- Verifikasi terbaru: tests/test_dashboard_charts.py + tests/test_live.py = 5 passed;
  git diff --check lulus. Ada peringatan deprecation Starlette/httpx.
- Verifikasi ini memakai data in-memory; tidak mengubah database salon dan tidak
  mengulang seluruh suite PostgreSQL. Belum commit/push untuk perubahan ini.

## Penghasilan bulanan untuk owner (1 Desember 2026)
- API owner-only GET /management/employees/{id}/income, query month=YYYY-MM opsional.
  Default bulan berjalan WIB; hanya pekerjaan Selesai menurut waktu_selesai.
  Ringkasan memuat jumlah layanan, nilai layanan, komisi tercatat, dan bagian komisi
  dari transaksi lunas. Riwayat semua bulan dan rincian pekerjaan ikut dikembalikan.
- Tidak memakai akumulasi sepanjang waktu atau menghitung ulang persentase komisi.
  Tidak memerlukan migrasi database; memakai detail_penugasan dan transaksi_header.
- Management Karyawan: daftar staf di kiri; tab Penghasilan, Layanan, Riwayat bulan
  di kanan. Pilihan Bulan ini atau bulan historis; buka rekap dengan klik dua kali/Enter.
  Data lama dibersihkan saat mengganti staf, respons terlambat tidak menimpa pilihan baru.
- Kartu ringkasan menyesuaikan lebar; catatan bisa digulir pada jendela minimum.
  README menjelaskan perbedaan nilai layanan, komisi, dan pembayaran gaji.
- Tes perhitungan API memory + PostgreSQL hasil restore lulus: batas bulan/tahun,
  tahun kabisat, status selesai, pemisahan staf, komisi historis, pembayaran,
  bulan kosong, timezone WIB, validasi parameter, dan pembatasan akses owner.
- Checkpoint: regresi GUI sedang berjalan setelah perbaikan layout. Screenshot
  final dan hasil regresi akan dicatat setelah pemeriksaan selesai.
- Verifikasi akhir: 10 passed untuk test_owner_income, test_connected_gui,
  dan test_login_gui, termasuk penghitungan pada backup PostgreSQL yang direstore
  ke schema uji terisolasi. Tes GUI diulang sesudah pengujian tombol Enter: 1 passed.
- Screenshot native owner-management, owner-management-compact (1000x700), dan
  owner-income-history sudah diperbarui serta diperiksa. Dua kartu nominal terlihat
  pada ukuran minimum; catatan dapat digulir. README menyertakan screenshot riwayat.
- compileall dan git diff --check lulus. Peringatan Starlette/httpx masih berasal
  dari dependency test yang ada. Tidak mengulang seluruh suite di checkpoint ini.
- Fitur selesai tanpa perubahan data database salon. Belum commit/push.
  Jalankan ulang start_server.py dan app.py agar endpoint serta GUI baru aktif.
  Gaji pokok, potongan, dan pencatatan transfer gaji belum menjadi bagian fitur ini.
- Cleanup: penghentian cluster TEST port 55439 ditolak karena peninjauan persetujuan
  otomatis kehabisan kuota (bukan penilaian tindakan tidak aman). Perintah tidak
  dijalankan; pg_isready mengonfirmasi cluster uji masih aktif. Database salon utama
  tidak disentuh. Penghentian cluster uji dapat dilakukan setelah persetujuan tersedia.

## Katalog database, koreksi riwayat, kunjungan gagal, README dan push (1 Desember 2026)
- Permintaan aktif: README natural dari awal sampai akhir beserta kredensial contoh
  dan screenshot; layanan/harga sesuai database; owner dapat koreksi riwayat dengan
  penanda dan audit; alasan wajib untuk batal/tidak terlayani; identitas serta waktu
  kejadian tampil pada history customer dan dashboard; setelah selesai push ke uat.
- Pemeriksaan DB kerja db_salon_pos:5432 dan API aktif /layanan sama-sama hanya
  berisi Full Hair Coloring 350000 (ID 1). Tidak menambahkan master contoh ke DB kerja.
- /catalog menampilkan sumber database/demo dan master dari repository aktif;
  GUI memuat ulang katalog saat halaman registrasi aktif, mempertahankan ID pilihan.
- Patch v9 additive: alasan dan waktu penutupan kunjungan, versi/timestamp edit,
  tabel history_edits menyimpan akun, alasan, snapshot sebelum/sesudah.
- Koreksi layanan selesai meliputi nilai, komisi, tanggal selesai, rating, feedback;
  perubahan total transaksi/akumulasi/rating dihitung atomik. Versi mencegah overwrite.
  Koreksi kunjungan gagal mencakup kategori batal/tidak terlayani dan alasannya.
- Pembatalan Live hanya sebelum pembayaran, mengembalikan ketersediaan staf.
  Popup alasan wajib; dashboard berisi daftar identitas/kontak/waktu/status/alasan.
- Checkpoint: tes terarah memory/PostgreSQL/GUI sedang berjalan. Patch v9 belum
  diterapkan ke DB kerja pada checkpoint ini. README dan screenshot final belum selesai.
- Patch v9 SUDAH diterapkan ke db_salon_pos dan readiness lulus. Pemeriksaan seluruh
  database non-template pada PostgreSQL lokal tidak menemukan master layanan lain;
  hanya db_salon_pos.public.layanan_salon, Full Hair Coloring 350000.
- README ditulis ulang sebagai 12 langkah pemakaian berurutan, dari prasyarat,
  demo/permanen, login, pelayanan, batal, pembayaran, laporan, koreksi, penghasilan,
  akun staf, penggunaan karyawan, sampai menutup app. Kredensial contoh DB dan demo
  dicantumkan sesuai izin pengguna. Password GUI lama tidak ditebak atau direset.
- Screenshot diperbarui menjadi 19 gambar jendela native dengan data sintetis,
  termasuk rekomendasi, popup alasan, pembayaran, feedback, kunjungan gagal dan koreksi.
  Tidak mengambil data customer asli. Layout registrasi dirapikan setelah review gambar.
- Galeri Playwright CLI lulus pada 1440/1000/390 px: 19 gambar termuat, label tersedia,
  tanpa overflow. Pemeriksa lokal lulus untuk 19 tautan README, dimensi PNG, dan UTF-8.
- Regresi pertama 104 passed/1 gagal fixture startup lama; fixture diperbarui dan
  tes ulang startup/history/booking PostgreSQL: 9 passed. Regresi final sedang berjalan
  setelah memperluas tes GUI koreksi nominal. Belum commit/push pada checkpoint ini.
- git fetch origin uat berhasil; tidak ada commit remote baru. Staging hanya berisi
  kode, tes, migrasi, panduan, dan screenshot. Word, venv, env dan sesi browser diabaikan.
- Verifikasi final: suite 104 passed + 1 gagal saat Tk membaca icons.tcl sebelum
  widget dibuat (gangguan instalasi/lingkungan yang pernah muncul). File tersebut
  tersedia dan terbaca (11037 bytes). Ulang test_connected_gui, test_history, serta
  test_booking_postgres: 8 passed, termasuk koreksi nominal melalui GUI, audit,
  pembatasan akses owner, konflik versi, dan persistensi PostgreSQL. Tidak ada retry
  otomatis/skip yang ditambahkan untuk menyembunyikan gangguan Tk.
- compileall, git diff --check, dan staged diff --check lulus. Masih ada warning
  deprecation Starlette/httpx dari dependency TestClient yang sudah ada.
- Browser dan server galeri telah ditutup. Cluster PostgreSQL TEST port 55439
  berhasil dihentikan; PostgreSQL salon utama tidak dihentikan.
- Semua kebutuhan implementasi dan dokumentasi selesai; commit/push uat menjadi
  langkah berikutnya. Perlu restart backend dan GUI untuk memuat kode baru.

## Owner menambah layanan dan mengatur harga (1 Desember 2026)
- Branch awal main/uat sama-sama a8c5c30, working tree bersih. Fitur dikerjakan di uat.
- Pemeriksaan ulang PostgreSQL lokal: hanya db_salon_pos.public.layanan_salon,
  berisi Full Hair Coloring 350000. Hair Cutting, Hair Coloring, dan Creambath & Spa
  adalah baris pada skills, bukan tiga layanan berharga; penjelasan ditambahkan ke README.
- Management mendapat tab Layanan: daftar master dari /catalog yang sama dengan Live,
  form Tambah layanan (nama, kategori, harga, durasi, skill), dan Simpan harga layanan terpilih.
- API POST /layanan, PATCH /layanan/{id}/harga, GET /skills khusus sesi owner.
  Repository PostgreSQL memakai INSERT/UPDATE tabel yang sudah ada; tidak perlu migrasi.
  MemoryRepository mempertahankan perilaku sama untuk demo. Harga tervalidasi Decimal.
- Skill boleh belum memiliki staf: layanan tetap terlihat, rekomendasi kosong, launcher
  memberi peringatan tanpa memblokir startup. Ketersediaan staf tetap diperiksa saat assign.
- Perubahan harga hanya pada master; harga, total, dan komisi transaksi lama tidak diubah.
  Live mengirim harga yang ditampilkan; repository memeriksa ulang dalam lock transaksi.
  Jika harga berubah setelah Cari staf, owner diminta Ubah data dan Cari staf kembali.
- Tes awal test_service_catalog + test_start_server: 17 passed, termasuk PostgreSQL hasil
  restore, persistensi koneksi baru, GUI tambah/harga/registrasi, nominal historis, harga
  kedaluwarsa, validasi input, dan akses owner. Tes tanpa staf dan regresi lanjutan berjalan.
- 3 screenshot baru: owner-services, owner-add-service, owner-services-compact.
  Capture memakai data buatan; form serta ukuran minimum sudah diinspeksi.
  README diperbarui; galeri dan pemeriksa visual kini mencakup 22 gambar.
- Tidak memasukkan layanan contoh ke DB kerja, tidak mengganti harga yang sudah ada.
  Belum commit/push pada checkpoint ini. Setelah verifikasi: push uat, merge main, push main.
- Verifikasi akhir: regresi relevan 31 passed (service catalog, startup, Live GUI/API,
  monthly income dan GUI responsiveness). Setelah penyederhanaan validasi skill,
  5 tes API memory/PostgreSQL lulus, termasuk skill tidak ditemukan dan tanpa staf.
  Launcher juga mengizinkan master layanan kosong agar owner dapat membuat layanan
  pertama melalui GUI; seluruh 13 tes launcher lulus. Tidak mengulang seluruh suite.
- Capture GUI sukses tanpa callback error. Galeri Playwright CLI: 22 gambar termuat
  dan tidak meluber pada 1440/1000/390 px. Semua 21 tautan README serta dimensi PNG lulus.
- compileall dan git diff --check lulus. Warning deprecation Starlette/httpx tetap
  berasal dari TestClient yang ada. Browser, server galeri dan cluster PostgreSQL
  pengujian telah ditutup; database salon utama tetap berjalan.
- Fitur siap dipublikasikan ke uat dan main. Pengguna cukup restart server serta GUI;
  tidak ada migrasi baru, restore, atau pemasangan dependency tambahan.
