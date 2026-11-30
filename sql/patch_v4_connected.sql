-- Jalankan setelah patch_v3_booking.sql; aman dijalankan ulang.
BEGIN;
ALTER TABLE reservasi_antrean ADD COLUMN IF NOT EXISTS token_hash VARCHAR(64);
ALTER TABLE transaksi_header ADD COLUMN IF NOT EXISTS waktu_bayar TIMESTAMP;

-- DDL awal hanya membuat tabel. Pasang trigger juga untuk instalasi tanpa restore backup.
CREATE OR REPLACE TRIGGER trg_after_insert_penugasan
AFTER INSERT ON detail_penugasan FOR EACH ROW EXECUTE FUNCTION fn_assign_karyawan();
CREATE OR REPLACE TRIGGER trg_before_update_penugasan
BEFORE UPDATE ON detail_penugasan FOR EACH ROW EXECUTE FUNCTION fn_selesai_atau_batal_penugasan();
COMMIT;
