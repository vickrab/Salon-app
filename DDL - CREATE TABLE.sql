-- ==========================================
-- 1. DOMAIN PELANGGAN (CUSTOMER)
-- ==========================================

CREATE TABLE customers (
    id_customer SERIAL PRIMARY KEY,
    nama_lengkap VARCHAR(100) NOT NULL,
    no_hp VARCHAR(20) UNIQUE NOT NULL,
    email VARCHAR(100),
    jenis_kelamin VARCHAR(1) CHECK (jenis_kelamin IN ('L', 'P')),
    tanggal_lahir DATE,
    poin_loyalty INT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE customer_salon_profiles (
    id_profile SERIAL PRIMARY KEY,
    id_customer INT UNIQUE NOT NULL REFERENCES customers(id_customer) ON DELETE CASCADE,
    tipe_rambut_kulit VARCHAR(100),
    riwayat_alergi TEXT,
    catatan_stylist TEXT
);

CREATE TABLE reservasi_antrean (
    id_reservasi SERIAL PRIMARY KEY,
    id_customer INT NOT NULL REFERENCES customers(id_customer),
    waktu_booking TIMESTAMP NOT NULL,
    tipe_kedatangan VARCHAR(20) CHECK (tipe_kedatangan IN ('Walk-in', 'Booking')) NOT NULL,
    status_antrean VARCHAR(20) CHECK (status_antrean IN ('Menunggu', 'Diproses', 'Selesai', 'Batal')) DEFAULT 'Menunggu',
    catatan_request TEXT
);

-- ==========================================
-- 2. DOMAIN SALON, KARYAWAN & SKILL
-- ==========================================

CREATE TABLE karyawan (
    id_karyawan SERIAL PRIMARY KEY,
    nama VARCHAR(100) NOT NULL,
    kontak VARCHAR(20) NOT NULL,
    role VARCHAR(20) CHECK (role IN ('Manager', 'Stylist', 'Therapist', 'Kasir')) NOT NULL,
    status_tersedia BOOLEAN DEFAULT TRUE,
    akumulasi_nilai DECIMAL(12, 2) DEFAULT 0.00, -- Akumulasi berkelanjutan lintas hari[cite: 1, 3]
    persentase_komisi DECIMAL(5, 2) DEFAULT 30.00,
    rating_rata_rata DECIMAL(3, 2) DEFAULT 0.00,
    last_assigned_at TIMESTAMP DEFAULT '1970-01-01 00:00:00' -- Penentu giliran jika akumulasi sama
);

CREATE TABLE skills (
    id_skill SERIAL PRIMARY KEY,
    nama_skill VARCHAR(50) UNIQUE NOT NULL,
    deskripsi TEXT
);

-- Pivot Table Many-to-Many Karyawan & Skill[cite: 4]
CREATE TABLE karyawan_skills (
    id_karyawan INT NOT NULL REFERENCES karyawan(id_karyawan) ON DELETE CASCADE,
    id_skill INT NOT NULL REFERENCES skills(id_skill) ON DELETE CASCADE,
    level_keahlian VARCHAR(20) CHECK (level_keahlian IN ('Junior', 'Senior', 'Master')) DEFAULT 'Junior',
    PRIMARY KEY (id_karyawan, id_skill)
);

CREATE TABLE layanan_salon (
    id_layanan SERIAL PRIMARY KEY,
    nama_layanan VARCHAR(100) NOT NULL,
    kategori VARCHAR(50) NOT NULL,
    id_skill_dibutuhkan INT NOT NULL REFERENCES skills(id_skill), -- Syarat skill layanan[cite: 3, 4]
    harga_dasar DECIMAL(12, 2) NOT NULL,
    estimasi_durasi_menit INT NOT NULL
);

-- ==========================================
-- 3. DOMAIN TRANSAKSI POS & PENUGASAN
-- ==========================================

CREATE TABLE transaksi_header (
    id_transaksi SERIAL PRIMARY KEY,
    id_customer INT NOT NULL REFERENCES customers(id_customer),
    id_reservasi INT REFERENCES reservasi_antrean(id_reservasi),
    id_manager INT NOT NULL REFERENCES karyawan(id_karyawan), -- Manager penilai & pemberi tugas
    total_tagihan DECIMAL(12, 2) DEFAULT 0.00,
    metode_pembayaran VARCHAR(20) CHECK (metode_pembayaran IN ('Tunai', 'QRIS', 'Debit', 'Transfer')),
    status_pembayaran VARCHAR(20) CHECK (status_pembayaran IN ('Belum Lunas', 'Lunas', 'Batal')) DEFAULT 'Belum Lunas',
    waktu_transaksi TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE detail_penugasan (
    id_penugasan SERIAL PRIMARY KEY,
    id_transaksi INT NOT NULL REFERENCES transaksi_header(id_transaksi) ON DELETE CASCADE,
    id_layanan INT NOT NULL REFERENCES layanan_salon(id_layanan),
    id_karyawan INT NOT NULL REFERENCES karyawan(id_karyawan),
    harga_disepakati DECIMAL(12, 2) NOT NULL, -- Harga hasil penilaian manager[cite: 1, 2]
    komisi_tercatat DECIMAL(12, 2) DEFAULT 0.00,
    waktu_mulai TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    waktu_selesai TIMESTAMP,
    status_tugas VARCHAR(20) CHECK (status_tugas IN ('Proses', 'Selesai', 'Dibatalkan')) DEFAULT 'Proses',
    rating_customer INT CHECK (rating_customer BETWEEN 1 AND 5)
);