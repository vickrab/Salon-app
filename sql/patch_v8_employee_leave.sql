BEGIN;
CREATE TABLE IF NOT EXISTS karyawan_libur (
    id_karyawan INTEGER NOT NULL REFERENCES karyawan(id_karyawan),
    tanggal DATE NOT NULL,
    diajukan_pada TIMESTAMP NOT NULL DEFAULT (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Jakarta'),
    PRIMARY KEY (id_karyawan, tanggal)
);
CREATE INDEX IF NOT EXISTS karyawan_libur_tanggal_idx ON karyawan_libur(tanggal);
COMMIT;
