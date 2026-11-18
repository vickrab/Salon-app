-- Jalankan SETELAH patch_trigger_rating.sql
-- 1) Guard: tugas yang sudah Selesai/Dibatalkan tidak boleh diubah statusnya lagi.
-- 2) Assign: tolak jika karyawan sedang sibuk (anti double-assign walau insert langsung ke DB).
-- 3) Index untuk query alokasi & laporan.

CREATE OR REPLACE FUNCTION public.fn_selesai_atau_batal_penugasan() RETURNS trigger
    LANGUAGE plpgsql AS $$
DECLARE
    v_persen_komisi DECIMAL(5,2);
    v_avg_rating DECIMAL(3,2);
BEGIN
    IF OLD.status_tugas <> 'Proses' AND NEW.status_tugas IS DISTINCT FROM OLD.status_tugas THEN
        RAISE EXCEPTION 'Tugas sudah %, status tidak bisa diubah lagi', OLD.status_tugas;
    END IF;

    IF NEW.status_tugas = 'Selesai' AND OLD.status_tugas <> 'Selesai' THEN
        SELECT persentase_komisi INTO v_persen_komisi FROM karyawan WHERE id_karyawan = NEW.id_karyawan;
        NEW.komisi_tercatat := NEW.harga_disepakati * (v_persen_komisi / 100.0);
        NEW.waktu_selesai := CURRENT_TIMESTAMP;

        UPDATE karyawan SET akumulasi_nilai = akumulasi_nilai + NEW.harga_disepakati,
                            status_tersedia = TRUE
        WHERE id_karyawan = NEW.id_karyawan;

        IF NEW.rating_customer IS NOT NULL THEN
            SELECT COALESCE(AVG(r), 0) INTO v_avg_rating FROM (
                SELECT rating_customer AS r FROM detail_penugasan
                WHERE id_karyawan = NEW.id_karyawan AND rating_customer IS NOT NULL
                  AND id_penugasan <> NEW.id_penugasan
                UNION ALL SELECT NEW.rating_customer) x;
            UPDATE karyawan SET rating_rata_rata = v_avg_rating WHERE id_karyawan = NEW.id_karyawan;
        END IF;

    ELSIF NEW.status_tugas = 'Dibatalkan' AND OLD.status_tugas <> 'Dibatalkan' THEN
        UPDATE karyawan SET status_tersedia = TRUE WHERE id_karyawan = NEW.id_karyawan;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION public.fn_assign_karyawan() RETURNS trigger
    LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status_tugas = 'Proses' THEN
        UPDATE karyawan SET status_tersedia = FALSE, last_assigned_at = CURRENT_TIMESTAMP
        WHERE id_karyawan = NEW.id_karyawan AND status_tersedia = TRUE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Karyawan % sedang sibuk', NEW.id_karyawan;
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE INDEX IF NOT EXISTS idx_penugasan_karyawan ON detail_penugasan (id_karyawan, status_tugas);
CREATE INDEX IF NOT EXISTS idx_transaksi_waktu    ON transaksi_header (waktu_transaksi);
CREATE INDEX IF NOT EXISTS idx_karyawan_skills_skill ON karyawan_skills (id_skill);

-- Opsional (enkapsulasi akumulasi_nilai): cabut update langsung untuk user aplikasi
-- REVOKE UPDATE (akumulasi_nilai) ON karyawan FROM app_user;
