BEGIN;
ALTER TABLE reservasi_antrean ADD COLUMN IF NOT EXISTS alasan_tidak_terlayani TEXT;
ALTER TABLE reservasi_antrean ADD COLUMN IF NOT EXISTS ditutup_pada TIMESTAMP;
ALTER TABLE reservasi_antrean ADD COLUMN IF NOT EXISTS edit_version INTEGER NOT NULL DEFAULT 0;
ALTER TABLE reservasi_antrean ADD COLUMN IF NOT EXISTS edited_at TIMESTAMP;
ALTER TABLE detail_penugasan ADD COLUMN IF NOT EXISTS edit_version INTEGER NOT NULL DEFAULT 0;
ALTER TABLE detail_penugasan ADD COLUMN IF NOT EXISTS edited_at TIMESTAMP;
CREATE TABLE IF NOT EXISTS history_edits (
    id_edit BIGSERIAL PRIMARY KEY,
    jenis TEXT NOT NULL CHECK (jenis IN ('layanan','kunjungan')),
    entity_id INTEGER NOT NULL,
    username TEXT NOT NULL,
    alasan TEXT NOT NULL,
    sebelum JSONB NOT NULL,
    sesudah JSONB NOT NULL,
    waktu_edit TIMESTAMP NOT NULL DEFAULT LOCALTIMESTAMP
);
CREATE INDEX IF NOT EXISTS history_edits_target ON history_edits(jenis,entity_id,id_edit);
COMMIT;
