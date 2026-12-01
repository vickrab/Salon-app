# Desain antarmuka Salon POS

Desain ini tetap menggunakan widget Tkinter/ttk dan Canvas Python. Arah visual:
salon yang hangat dan tenang, dengan data operasional yang mudah dibaca.

## Panduan dan keputusan

Skill [UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill)
dipasang dari repositori resmi menggunakan skill-installer. Pencarian
`beauty salon management dashboard` menyarankan Soft UI Evolution dan pasangan
serif/sans; pencarian `internal operations dashboard` menyarankan gaya minimal
berbasis grid. Bagian pola halaman keduanya masih berupa landing page, sehingga
tidak diterapkan ke dashboard operasional. Tidak ada panduan khusus Tkinter dalam
skill; implementasi desktop mengikuti widget dan pola aplikasi yang sudah ada.

- Latar krem `#F5F3ED`, teks `#243B33`, aksen hijau `#285E49`.
- Georgia untuk judul utama; Segoe UI untuk form, navigasi, dan data. Memakai font
  lokal Windows, tanpa unduhan font saat aplikasi dijalankan.
- Konten berjarak konsisten, label input selalu terlihat, fokus keyboard terlihat.
- Satu aksi utama per langkah. Tombol memakai kata kerja: Cari staf, Mulai layanan,
  Ubah data, dan Tidak terlayani.
- Form akun langsung menggunakan staf yang dipilih di tabel. Tidak memilih ulang.
- Warna tidak menjadi satu-satunya penanda: grafik punya judul, angka, dan tabel Detail.
- Tidak memakai animasi atau gambar tema yang diregangkan karena renderer Tk pada
  lingkungan ini pernah macet dengan elemen gambar tersebut.
- Nominal memakai format Indonesia, misalnya `Rp 175.000,00`.

## Grafik

| Data | Bentuk | Alasan |
|---|---|---|
| Pemasukan per tanggal | Garis dengan titik | Memperlihatkan perubahan dari hari ke hari |
| Jumlah layanan selesai | Donat dengan legenda | Memperlihatkan proporsi jenis layanan |
| Nilai layanan tiap staf | Batang horizontal | Memudahkan perbandingan nilai dan nama |
| Rating staf | Titik pada sumbu tetap 1–5 | Menjaga arti skala rating; tidak menyamakan kosong dengan nol |
| Total pemasukan/tamu tidak terlayani | Angka ringkas | Menonjolkan hasil yang perlu cepat dibaca |

Hari tanpa pembayaran di antara tanggal pertama dan terakhir ditampilkan sebagai
nol pada grafik garis. Donat menampilkan maksimal lima kelompok; tabel Detail
tetap berisi seluruh jenis layanan. Daftar panjang dan dashboard dapat digulir.

## Verifikasi

Screenshot dibuat oleh `tools/capture_ui.py` dari jendela Tkinter asli, dengan data
sintetis dan API in-memory. Login, Live, dashboard, Management, akun staf, Income,
Feedback, dan Shift dicakup. Feedback juga diperiksa pada ukuran 1000×700.

`tests/test_dashboard_charts.py` memeriksa pemetaan grafik, data kosong/nol,
tanggal kosong, rating tanpa nilai, rasio kontras teks, dan format rupiah.
Tes GUI lain memeriksa login, akun, pembayaran, komisi, feedback, dan libur.

Playwright CLI digunakan untuk **galeri dokumentasi**, bukan untuk mengendalikan
Tkinter. `tools/check_gallery.js` memeriksa gambar dan overflow galeri pada tiga
ukuran layar. Galeri tidak merupakan aplikasi web salon atau mockup pengganti GUI.
