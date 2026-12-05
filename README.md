# Salon POS

Salon POS membantu owner mencatat customer yang datang, membagikan pekerjaan kepada karyawan, mencatat pembayaran, dan memeriksa pemasukan salon. Karyawan memakai aplikasi yang sama untuk melihat pekerjaan, komisi, feedback, dan mengajukan libur.

Customer tidak perlu membuat akun. Owner cukup mengisi identitas dan layanan saat customer datang, lalu mencatat pembayaran serta feedback ketika pelayanan selesai.

![Halaman registrasi customer](docs/screenshots/owner-live.png)

Panduan ini mengikuti urutan pemakaian dari persiapan sampai selesai. Screenshot berasal dari GUI Python dengan **data contoh**; nama, harga, dan jumlah pada gambar bisa berbeda dari database yang kamu pakai.

## 1. Siapkan aplikasi

Gunakan Windows dengan Python yang menyertakan Tkinter. Proyek ini dikembangkan menggunakan Python 3.13. PostgreSQL diperlukan untuk menyimpan data permanen, tetapi kamu bisa belajar memakai mode demo tanpa database.

Jika belum memiliki folder proyek, unduh ZIP dari branch `uat` pada repository ini, lalu ekstrak. Pasang Python terlebih dahulu jika perintah `python --version` belum dikenali. Pada pemasangan Python, sertakan Tcl/Tk dan aktifkan pilihan menambahkan Python ke PATH. Setelah itu buka ulang terminal.

Buka terminal di folder `Salon-app`. Semua perintah utama di panduan ini menggunakan **Git Bash**. Untuk pemasangan pertama:

```bash
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
```

Kalau `.venv` sudah ada, cukup jalankan perintah instalasi requirements. Tidak perlu mengaktifkan `.venv` karena perintah langsung menunjuk Python yang benar.

Jika memakai **PowerShell**, bentuk perintahnya:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Gunakan `/` pada Git Bash dan `\` pada PowerShell. Node.js serta Playwright tidak diperlukan untuk menjalankan aplikasi salon.

## 2. Pilih cara menjalankan

Pilih **demo** untuk mencoba alur atau **database permanen** untuk memakai data salon. Jalankan salah satu saja karena keduanya memakai port `8000`.

### Pilihan A: demo tanpa PostgreSQL

Di terminal pertama, jalankan:

```bash
./.venv/Scripts/python.exe -m uvicorn salon_pos.demo:create_demo_app --factory --host 127.0.0.1 --port 8000
```

Biarkan terminal ini terbuka. Buka terminal kedua di folder yang sama:

```bash
./.venv/Scripts/python.exe app.py
```

Masuk melalui GUI dengan akun berikut:

| Peran | Username | Password |
|---|---|---|
| Owner | `owner` | `SalonDemo123!` |
| Karyawan Sari | `sari` | `SalonDemo123!` |
| Karyawan Dewi | `dewi` | `SalonDemo123!` |

Demo menyediakan **Potong rambut Rp75.000** dan **Creambath Rp120.000**. Transaksi awal masih kosong. Coba selesaikan satu kunjungan untuk mengisi laporan dan komisi.

**Data demo hilang ketika server demo dihentikan.** Akun dan layanan demo tidak otomatis dimasukkan ke database permanen.

### Pilihan B: memakai database permanen

Pastikan PostgreSQL berjalan. Jika database proyek sudah terpasang, jalankan di terminal pertama:

```bash
./.venv/Scripts/python.exe start_server.py --migrate
```

`--migrate` menerapkan pembaruan tabel untuk versi ini, termasuk alasan kunjungan gagal dan jejak koreksi riwayat, lalu menjalankan server. Untuk pemakaian berikutnya, cukup:

```bash
./.venv/Scripts/python.exe start_server.py
```

Isi koneksi saat diminta. Konfigurasi contoh pada laptop pengembangan:

| Isian | Nilai contoh |
|---|---|
| Host | `127.0.0.1` |
| Port | `5432` |
| Database | `db_salon_pos` |
| Username PostgreSQL | `postgres` |
| Password PostgreSQL | `admin123` |

Password tidak terlihat saat diketik. Ini normal. Kredensial di atas untuk **database**, sedangkan akun owner/karyawan digunakan pada halaman login GUI. Kredensial ini didokumentasikan untuk proyek contoh; instalasi PostgreSQL lain bisa memakai password berbeda.

Setelah server berjalan, biarkan terminal pertama terbuka. Buka terminal kedua:

```bash
./.venv/Scripts/python.exe app.py
```

Tidak perlu memasukkan username, password aplikasi, atau kunci owner melalui argumen terminal. Login dan pembuatan akun dilakukan di GUI.

### Jika database belum tersedia

Pasang PostgreSQL beserta alat perintahnya (`psql` dan `createdb`) terlebih dahulu. Simpan password user `postgres` yang kamu buat saat instalasi dan pastikan service PostgreSQL berjalan. Jika hanya ingin mencoba menu aplikasi, gunakan demo agar langkah ini bisa dilewati.

File `backup_db_salon_pos.sql` berisi tabel dan data awal proyek. Buat database kosong lalu restore backup. Contoh berikut memakai PostgreSQL di `H:/Postgres`; sesuaikan dengan lokasi instalasimu:

```bash
"H:/Postgres/bin/createdb.exe" -h 127.0.0.1 -U postgres -W db_salon_pos
"H:/Postgres/bin/psql.exe" -X -h 127.0.0.1 -U postgres -W -d db_salon_pos --single-transaction -v ON_ERROR_STOP=1 -f backup_db_salon_pos.sql
./.venv/Scripts/python.exe start_server.py --migrate
```

Restore hanya dilakukan sekali ke database baru yang kosong. Jika database sudah berisi transaksi, cukup jalankan migrasi tanpa restore ulang. `DDL - CREATE TABLE.sql` merupakan alternatif struktur kosong bagi pengembang; pengguna biasa cukup memakai backup.

### Mengelola karyawan dan layanan

Di **Management > Karyawan**, klik **Tambah karyawan** untuk membuat identitas staf baru. Daftar langsung dimuat ulang setelah disimpan. Pilih staf lalu gunakan **Edit skill** untuk mengatur Junior/Senior/Master; tanda `-` menghapus keahlian tersebut. Gunakan **Akun staf** untuk membuat atau mengedit username dan password staf terpilih. Username login berbeda dari nama karyawan. Kosongkan password saat mengedit untuk mempertahankan password lama. Perubahan akun mengakhiri sesi staf sehingga perlu login kembali; ID karyawan, riwayat layanan, dan komisi tetap tersimpan.

Di **Management > Layanan**, pilih layanan lalu gunakan **Edit layanan** untuk mengubah nama, kategori, harga, durasi, dan keahlian. Harga transaksi lama tetap tersimpan. **Hapus staf** dan **Hapus layanan** meminta konfirmasi dan hanya menghapus data yang belum terhubung dengan akun, jadwal, atau transaksi; data yang sudah dipakai ditolak agar riwayat tetap utuh.

## 3. Masuk atau buat owner pertama

Saat `app.py` dibuka, aplikasi memeriksa apakah owner sudah ada:

- Jika belum ada, muncul **Buat akun owner pertama**. Isi username, password minimal 8 karakter, dan konfirmasi, lalu simpan.
- Jika sudah ada, muncul **Masuk ke Salon POS**. Gunakan username serta password akun yang pernah dibuat.

![Halaman login](docs/screenshots/login.png)

Database di laptop pengembangan sudah memiliki username `owner`, `siska`, `rina`, dan `santi`. Password akun GUI mengikuti password yang dibuat saat pendaftaran. Password tersimpan sebagai hash sehingga password lama tidak bisa dibaca kembali dari database; README tidak menetapkan ulang password akun itu. Jika ingin mencoba dengan kredensial yang pasti tersedia, gunakan mode demo dan tabel akun pada langkah 2.

| Akun | Menu |
|---|---|
| Owner | Live, Dashboard, Management |
| Manager | Live |
| Karyawan | Income, Feedback, Shift |

Klik **Keluar akun** di kiri bawah untuk berganti pengguna. Customer tidak memiliki akun login pada alur aplikasi ini.

## 4. Catat customer dan mulai layanan

Buka **Live**, lalu tab **Registrasi**:

1. Isi **Nama customer**.
2. Isi nomor telepon dan email bila ada. Keduanya opsional.
3. Pilih **Layanan & harga**.
4. Klik **Cari staf**.
5. Periksa staf yang disarankan, lalu klik **Mulai layanan**.

![Rekomendasi staf sebelum memulai layanan](docs/screenshots/owner-recommendation.png)

Rekomendasi mempertimbangkan skill, ketersediaan, jadwal libur, dan giliran berdasarkan akumulasi nilai layanan. Klik **Ubah data** jika ingin memperbaiki form. Setelah layanan dimulai, kunjungan muncul pada **Kunjungan berjalan**.

### Memastikan sumber layanan dan harga

Di bawah pilihan layanan, keterangan **Sumber** memperlihatkan nama database, mode, serta jumlah layanan. Pada mode permanen, layanan dan harga dibaca dari database yang terhubung ke server. Klik **Muat layanan** setelah master layanan berubah; daftar juga diperbarui saat registrasi aktif dan belum dikonfirmasi.

Pada pemeriksaan `db_salon_pos` tanggal 1 Desember 2026, master berisi **Full Hair Coloring Rp350.000**. Jika yang muncul Potong rambut dan Creambath dengan harga demo, periksa apakah server masih memakai mode demo. Jika layanan berada di database lain, arahkan koneksi server ke database tersebut.

Database juga memiliki keahlian Hair Cutting, Hair Coloring, serta Creambath & Spa. **Keahlian staf berbeda dari layanan yang dijual**: keahlian belum memiliki harga layanan dan tidak otomatis masuk pilihan Registrasi. Gunakan menu berikut untuk membuat layanannya.

### Tambah layanan dan atur harga (owner)

1. Buka **Management → Layanan**. Semua layanan dari sumber database aktif tampil di sini.
2. Klik **Tambah layanan**, lalu isi nama, kategori, harga, dan estimasi durasi dalam menit.
3. Pilih **Keahlian yang dibutuhkan**. Jumlah staf yang memiliki keahlian itu ditampilkan pada pilihan.
4. Klik **Simpan layanan**. Layanan langsung tersimpan ke database dan muncul pada daftar.
5. Kembali ke **Live → Registrasi** atau klik **Muat layanan** untuk memilih layanan baru.

![Form tambah layanan owner](docs/screenshots/owner-add-service.png)

Untuk mengganti harga, pilih baris layanan, isi **Harga baru**, lalu klik **Simpan harga**. Gunakan angka seperti `150000` atau `150000.50`, tanpa `Rp` dan pemisah ribuan.

![Daftar layanan dan pengaturan harga](docs/screenshots/owner-services.png)

Harga baru berlaku untuk kunjungan yang dibuat berikutnya. Harga dan total kunjungan yang sudah dicatat tetap mengikuti harga saat dibuat. Jika harga berubah ketika Registrasi sedang menunggu konfirmasi, aplikasi meminta **Ubah data → Cari staf** kembali sebelum memulai layanan.

Layanan dengan keahlian yang belum dimiliki staf tetap tersimpan dan terlihat pada daftar. Pelayanan baru bisa dimulai setelah ada staf dengan keahlian yang sesuai. Pada mode demo, perubahan tersimpan sementara sampai server demo dihentikan; pada mode PostgreSQL, perubahan tetap ada setelah aplikasi dibuka kembali.

### Customer yang datang kembali

Gunakan nama, nomor telepon, dan email yang sama agar kunjungan menggunakan ID customer yang sama. Spasi tepi dan huruf besar/kecil pada nama/email dinormalisasi; nomor seperti `0812...` dan `+62812...` disamakan.

Jika salah satu identitas berbeda, customer dianggap berbeda. Nama sama dengan kedua kontak kosong memakai satu identitas, jadi isi kontak untuk membedakan orang yang kebetulan bernama sama.

## 5. Catat tamu batal atau tidak terlayani

Setelah **Cari staf**, tersedia tombol **Tidak terlayani** dan **Tamu batal**. Gunakan Tidak terlayani ketika salon tidak bisa melayani, misalnya staf penuh. Gunakan Tamu batal ketika customer memilih membatalkan.

1. Klik tombol yang sesuai.
2. Isi alasan pada popup, 3 sampai 1.000 karakter.
3. Klik **Simpan alasan**. Pilih **Kembali** jika tidak jadi mencatatnya.

![Popup alasan tidak terlayani](docs/screenshots/owner-failure-reason.png)

Identitas, layanan, waktu kejadian, status, dan alasan disimpan ke riwayat customer. Kunjungan ini tidak menghasilkan pemasukan atau komisi.

Jika kunjungan sudah dimulai tetapi **belum dibayar**, tombol **Tamu batal** juga tersedia pada kartu **Kunjungan berjalan**. Pembatalan menutup kunjungan dan membuat staf kembali tersedia. Kunjungan yang sudah dibayar tidak dapat dibatalkan melalui tombol ini.

## 6. Bayar dan selesaikan kunjungan

Buka **Kunjungan berjalan**. Setiap kartu menunjukkan nama customer, layanan, karyawan, total, dan status pembayaran.

![Kunjungan yang sedang berjalan](docs/screenshots/owner-ongoing.png)

Ketika customer membayar:

1. Klik **Bayar** pada kartu customer.
2. Pilih **QRIS**, **Debit**, atau **Cash**.
3. Setelah uang diterima, klik **Konfirmasi pembayaran**.

![Pencatatan pembayaran](docs/screenshots/owner-payment.png)

Aplikasi mencatat pembayaran yang diterima salon. QRIS dan Debit belum terhubung ke penyedia pembayaran untuk memproses atau memverifikasi uang secara otomatis.

Setelah pembayaran tercatat:

1. Isi rating 1 sampai 5 jika ada.
2. Isi feedback maksimal 1.000 karakter jika ada. Rating dan feedback boleh kosong.
3. Klik **Submit & selesaikan kunjungan**.

![Rating dan feedback setelah pembayaran](docs/screenshots/owner-checkout-feedback.png)

Kunjungan selesai, riwayat diperbarui, komisi dicatat, dan staf kembali tersedia. Jika jendela ditutup setelah pembayaran, klik **Lanjutkan feedback** pada kartu customer tanpa membayar ulang.

## 7. Baca dashboard owner

Buka **Dashboard**. Pilih **Semua waktu**, **Hari ini**, **7 hari terakhir**, atau **30 hari terakhir**. Klik **Muat ulang** untuk mengambil data terbaru.

![Ringkasan dan grafik pemasukan](docs/screenshots/owner-dashboard.png)

| Tampilan | Artinya |
|---|---|
| Pemasukan | Total pembayaran lunas dan jumlah transaksinya |
| Tamu tidak terlayani | Jumlah kunjungan yang ditandai tidak terlayani |
| Garis pemasukan harian | Perubahan pemasukan dari hari ke hari |
| Donat layanan | Jumlah dan proporsi layanan selesai |
| Batang nilai layanan | Perbandingan nilai layanan yang dihasilkan setiap staf |
| Titik rating | Rata-rata rating staf pada skala 1 sampai 5 |

Gulir untuk melihat seluruh panel. Klik **Detail** untuk memperbesar grafik serta membuka tabel nilainya. Jika jenis layanan banyak, donat menggabungkan sebagian kategori sebagai **Lainnya**, sementara tabel Detail tetap lengkap. Staf tanpa rating diberi keterangan.

![Nilai layanan dan rating staf](docs/screenshots/owner-dashboard-performance.png)

Bagian **Riwayat tamu batal / tidak terlayani** memuat nama, telepon, email, tanggal dan jam WIB, status, serta alasan. Pilih baris untuk membaca identitas dan alasan lengkap di bawahnya. Gulir mendatar untuk melihat kolom yang belum terlihat.

![Identitas dan alasan kunjungan gagal](docs/screenshots/owner-failed-visits.png)

Pemasukan mengikuti tanggal pembayaran. Layanan dan rating mengikuti tanggal pekerjaan selesai. Kunjungan gagal mengikuti waktu penutupan; untuk data lama yang belum punya waktu penutupan, aplikasi memakai waktu kunjungan tercatat. Pemasukan belum memperhitungkan biaya usaha sehingga belum merupakan laba bersih.

## 8. Cari dan koreksi riwayat customer

Buka **Management**, pilih **Customer**, cari nama, lalu klik baris customer. Riwayat memperlihatkan layanan serta kunjungan batal/tidak terlayani. Alasan kunjungan gagal ditampilkan pada kolom feedback riwayat.

Jika ada kesalahan pencatatan:

1. Pilih layanan selesai atau kunjungan batal/tidak terlayani.
2. Klik **Koreksi / jejak perubahan**.
3. Untuk layanan selesai, perbaiki nilai layanan, komisi, waktu selesai WIB, rating, atau feedback. Isi nominal sebagai angka seperti `350000` atau `350000.50`, tanpa `Rp` dan pemisah ribuan.
4. Untuk kunjungan gagal, perbaiki kategori Batal/Tidak terlayani atau alasannya.
5. Isi **Alasan koreksi**, lalu klik **Simpan koreksi**.

![Form koreksi riwayat](docs/screenshots/owner-history-edit.png)

Kolom **Perubahan** menunjukkan **Asli** atau **Diedit ... kali**. Buka kembali dialog dan pilih **Jejak perubahan** untuk memeriksa akun pengedit, waktu, alasan, serta data sebelum dan sesudah koreksi. Catatan perubahan lama tetap tersimpan.

Koreksi nominal memperbarui total transaksi, laporan, dan akumulasi karyawan. Perubahan tanggal selesai dapat memindahkan penghasilan ke bulan lain. Koreksi catatan tidak memproses pengembalian uang atau transfer. Jika riwayat sudah diubah dari jendela lain, muat ulang sebelum menyimpan lagi agar data terbaru tidak tertimpa.

## 9. Lihat penghasilan karyawan per bulan

Di **Management**, buka **Karyawan**, lalu klik nama staf pada daftar kiri.

![Penghasilan bulanan staf yang dipilih](docs/screenshots/owner-management.png)

- **Penghasilan**: nilai layanan dan komisi karyawan.
- **Layanan**: rincian pekerjaan pembentuk angka tersebut; koreksi riwayat juga bisa dibuka di sini.
- **Riwayat bulan**: rekap penghasilan pada bulan lain.

Pilihan awal **Bulan ini** menghitung sejak tanggal 1 menurut waktu pekerjaan selesai dalam WIB. Pekerjaan bulan sebelumnya, pekerjaan berjalan, dan pekerjaan dibatalkan tidak ikut dijumlahkan.

![Rekap bulan sebelumnya](docs/screenshots/owner-income-history.png)

Pilih bulan `YYYY-MM` pada pilihan **Bulan**, atau klik dua kali baris **Riwayat bulan**. Dengan keyboard, pilih baris lalu tekan Enter. Pilih **Bulan ini** untuk kembali. Bulan kosong menampilkan nol. Pada jendela kecil, gulir ringkasan untuk membaca catatan di bawah kartu.

**Nilai layanan** adalah harga layanan yang dihasilkan staf. **Komisi** adalah bagian karyawan yang tercatat. Ringkasan memisahkan komisi transaksi customer lunas dan belum lunas. Gunakan sebagai acuan penggajian; gaji pokok, potongan, dan pencatatan transfer gaji belum tersedia.

## 10. Buat akun staf

Owner membuat akun untuk staf yang sudah terdaftar di database:

1. Buka **Management**, lalu **Karyawan**.
2. Pilih nama staf dan klik **Buat akun staf terpilih**.
3. Periksa nama pada form, lalu isi username, password minimal 8 karakter, dan konfirmasi.
4. Klik **Buat akun**. Berikan username dan password tersebut kepada staf.

![Form akun staf terpilih](docs/screenshots/create-account.png)

Nama tidak perlu dipilih ulang. Akun terhubung ke staf yang tadi diklik dan tersimpan di database. Jika staf sudah punya akun, form menunjukkan username aktif dan mencegah akun kedua.

Profil Manager memperoleh menu Live; Stylist/Therapist memperoleh menu karyawan. Owner mengelola layanan dan harga melalui tab **Layanan**. Pembuatan profil staf baru, pengaturan keahlian staf, dan persentase komisi belum tersedia melalui GUI; data tersebut disiapkan di database.

## 11. Gunakan akun karyawan

Klik **Keluar akun**, lalu masuk dengan akun yang dibuat owner. Untuk demo, gunakan `sari` atau `dewi` dengan password `SalonDemo123!`. Karyawan hanya melihat data yang terhubung ke akunnya.

### Income: pekerjaan dan komisi

Income memperlihatkan total komisi, bagian dari transaksi lunas/belum lunas, serta riwayat aktivitas, layanan, tanggal, status, dan komisi.

![Income karyawan](docs/screenshots/employee-income.png)

Pilihan periode menyaring riwayat. Angka besar tetap total komisi sepanjang waktu; ringkasan periode berada pada bagian riwayat aktivitas. Pekerjaan berjalan belum menambah komisi. Komisi tercatat belum membuktikan bahwa uang sudah ditransfer ke rekening.

### Feedback: penilaian customer

Klik baris layanan untuk membaca feedback. Teks lebih dari 120 karakter diringkas; klik **Lihat lengkap** untuk membaca seluruh teks yang dapat digulir.

![Feedback karyawan](docs/screenshots/employee-feedback.png)

Rating kosong tidak dianggap nol dan tidak masuk rata-rata. Nilai rata-rata memakai dua desimal, sedangkan gambar bintang dibulatkan untuk tampilan.

### Shift: ajukan libur

Isi tanggal `YYYY-MM-DD`, misalnya `2026-12-08`, lalu klik **Ajukan libur**. Aplikasi menunjukkan tanggal paling awal yang boleh dipilih.

![Pengajuan dan riwayat libur](docs/screenshots/employee-shift.png)

Aturannya:

- Ajukan minimal H-7. Pada 1 Desember, tanggal paling awal adalah 8 Desember.
- Maksimal 2 karyawan libur pada hari yang sama. Pengajuan ketiga ditolak dan meminta memilih hari lain.
- Satu karyawan tidak bisa mengajukan tanggal yang sama dua kali.
- Pengajuan yang sesuai aturan langsung dicatat tanpa persetujuan owner tambahan.
- Staf yang libur tidak masuk rekomendasi penugasan pada hari itu.

Riwayat ada di bawah form. Pembatalan atau perubahan pengajuan libur tersimpan belum tersedia di GUI. Perhitungan tanggal menggunakan WIB.

Halaman aktif Live, Dashboard, Income, Feedback, dan Shift diperbarui berkala. Gunakan **Muat ulang** jika ingin mengambil data terbaru saat itu juga.

## 12. Tutup dan buka kembali aplikasi

Klik **Keluar akun** untuk berganti pengguna atau tutup GUI jika sudah selesai. Pada terminal server, tekan **Ctrl+C** untuk menghentikannya.

Data PostgreSQL tetap tersimpan. Saat ingin memakai lagi, jalankan `start_server.py` pada terminal pertama dan `app.py` pada terminal kedua. Data demo kembali ke kondisi awal setiap kali server demo dimulai ulang.

Setelah memperbarui kode, tutup GUI dan server lama. Jalankan `start_server.py --migrate` bila ada pembaruan database, kemudian buka GUI kembali agar menggunakan versi terbaru.

## Jika menemui kendala

| Kendala | Yang dilakukan |
|---|---|
| `No module named psycopg2` | Jalankan `./.venv/Scripts/python.exe -m pip install -r requirements.txt`, lalu gunakan Python `.venv` untuk membuka server |
| Git Bash menampilkan `command not found` | Gunakan `./.venv/Scripts/python.exe` dengan slash `/` |
| Tidak bisa menghubungi server | Pastikan terminal server masih berjalan, lalu klik **Periksa koneksi** pada login |
| Password PostgreSQL ditolak | Periksa koneksi database; contoh proyek memakai `postgres` / `admin123` |
| Login GUI ditolak | Gunakan password akun GUI; akun demo hanya tersedia pada server demo |
| Database tidak ditemukan | Periksa nama; jika instalasi baru, ikuti restore database kosong pada langkah 2 |
| Patch belum lengkap | Hentikan server lama lalu jalankan `start_server.py --migrate` |
| Layanan/harga berbeda | Periksa **Sumber**, database yang dipilih, dan mode demo; klik **Muat layanan** |
| Port 8000 sedang dipakai | Hentikan server lama dengan Ctrl+C sebelum menjalankan yang baru |
| Tidak ada staf tersedia | Periksa pekerjaan berjalan, jadwal libur, dan skill staf |
| Tombol buat akun belum aktif | Pilih nama staf pada tabel Management |
| Koreksi ditolak karena data berubah | Muat ulang riwayat dan periksa edit terbaru sebelum menyimpan lagi |
| Sebagian tabel atau catatan belum terlihat | Gulir vertikal/mendatar atau perbesar jendela; ukuran minimum 1000 × 700 |
| Tk tidak menemukan `init.tcl` | Gunakan Python dengan Tcl/Tk dan buat `.venv` dari instalasi tersebut |

Pemeriksaan koneksi dan kesiapan database tanpa membuka server:

```bash
./.venv/Scripts/python.exe start_server.py --check
```

## Fitur yang belum tersedia

Fokus aplikasi saat ini adalah pelayanan onsite. Endpoint booking/status/rating lama masih ada untuk pengembangan, tetapi aplikasi customer web/mobile, konsultasi/chat, slot booking, dan jam buka belum tersedia sebagai alur GUI pengguna. Reset password, transfer komisi, pengembalian pembayaran otomatis, serta pengaturan profil/keahlian staf melalui GUI juga belum tersedia. Pengelolaan layanan saat ini mencakup penambahan layanan dan perubahan harga.

## Catatan pengembang

Bagian ini opsional; pengguna cukup mengikuti langkah 1 sampai 12.

Aplikasi memakai Tkinter/ttk untuk GUI, FastAPI untuk server, PostgreSQL untuk data permanen, serta repository in-memory untuk demo dan tes.

| Lokasi | Isi |
|---|---|
| `app.py` | Jendela, login, navigasi |
| `views.py`, `ui_theme.py` | Komponen, form akun, tabel, warna, font |
| `live_views.py`, `history_views.py` | Live, pembayaran, dashboard, Management, alasan, koreksi |
| `employee_views.py` | Income, Feedback, Shift |
| `booking_views.py` | GUI booking lama untuk tes/integrasi |
| `salon_pos/` | API, autentikasi, aturan bisnis, repository, client HTTP |
| `start_server.py`, `sql/` | Pemeriksaan dan pembaruan database |
| `tests/` | Tes fungsi, API, GUI, PostgreSQL |
| `tools/capture_ui.py`, `docs/screenshots/` | Pembuatan dan hasil screenshot |
| `WORK_LOG.md` | Catatan pekerjaan dan checkpoint |

Server default berada di `http://127.0.0.1:8000`, dokumentasi API di `http://127.0.0.1:8000/docs`. `DATABASE_URL` menggantikan prompt koneksi server; `SALON_API_URL` mengatur alamat backend GUI.

Jalankan tes:

```bash
./.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider
```

Tes PostgreSQL memerlukan `SALON_TEST_DATABASE_URL` menuju database pengujian dan `psql` pada PATH untuk tes restore. Tes memakai schema sementara yang dibersihkan setelah selesai. Tes GUI memerlukan desktop aktif dan Tcl/Tk.

Buat ulang screenshot pada Windows:

```bash
./.venv/Scripts/python.exe -m pip install -r requirements-visual.txt
./.venv/Scripts/python.exe tools/capture_ui.py
```

Skrip membuka jendela dengan data buatan, mengambil screenshot, lalu menutupnya. Skrip tidak mengakses database salon.

Desain mengikuti [UI/UX Pro Max dari Nextlevelbuilder](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill); keputusan penerapannya ada di [docs/design.md](docs/design.md). [Galeri screenshot](docs/ui-preview.html) dapat dibuka melalui server lokal:

```bash
./.venv/Scripts/python.exe -m http.server 8765 --bind 127.0.0.1 --directory docs
```

Buka `http://127.0.0.1:8765/ui-preview.html`. Galeri merupakan dokumentasi tampilan; aplikasi tetap berjalan sebagai GUI Python.

Playwright CLI memeriksa galeri di browser. Jika ingin menjalankannya, pasang Node.js dan CLI, biarkan server galeri di atas berjalan, lalu gunakan terminal lain:

```bash
npm install -g @playwright/cli@latest
playwright-cli -s=salon-visual open http://127.0.0.1:8765/ui-preview.html --browser msedge
playwright-cli -s=salon-visual run-code --filename=tools/check_gallery.js
playwright-cli -s=salon-visual close
```

Playwright memeriksa gambar dan tata letak galeri. Interaksi GUI desktop diperiksa melalui tes Tkinter.
