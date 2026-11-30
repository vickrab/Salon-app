-- Jalankan setelah patch_v2_guard.sql. Data reservasi lama tetap dipertahankan.
BEGIN;
ALTER TABLE reservasi_antrean ADD COLUMN IF NOT EXISTS id_layanan INT
    REFERENCES layanan_salon(id_layanan);
CREATE INDEX IF NOT EXISTS idx_reservasi_customer_waktu
    ON reservasi_antrean (id_customer, waktu_booking);
COMMIT;
