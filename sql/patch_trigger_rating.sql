-- Perbaikan bug rating di fn_selesai_atau_batal_penugasan.
-- Masalah: trigger BEFORE UPDATE menghitung AVG dari tabel yang barisnya masih OLD,
-- jadi rating customer yang baru diberikan TIDAK ikut terhitung (rating_rata_rata selalu tertinggal 1 tugas).
-- Perbaikan: hitung rata-rata dari baris lain + NEW.rating_customer.

CREATE OR REPLACE FUNCTION public.fn_selesai_atau_batal_penugasan() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_persen_komisi DECIMAL(5,2);
    v_avg_rating DECIMAL(3,2);
BEGIN
    IF NEW.status_tugas = 'Selesai' AND OLD.status_tugas <> 'Selesai' THEN
        SELECT persentase_komisi INTO v_persen_komisi
        FROM karyawan WHERE id_karyawan = NEW.id_karyawan;

        NEW.komisi_tercatat := NEW.harga_disepakati * (v_persen_komisi / 100.0);
        NEW.waktu_selesai := CURRENT_TIMESTAMP;

        UPDATE karyawan
        SET akumulasi_nilai = akumulasi_nilai + NEW.harga_disepakati,
            status_tersedia = TRUE
        WHERE id_karyawan = NEW.id_karyawan;

        IF NEW.rating_customer IS NOT NULL THEN
            SELECT COALESCE(AVG(r), 0) INTO v_avg_rating
            FROM (
                SELECT rating_customer AS r FROM detail_penugasan
                WHERE id_karyawan = NEW.id_karyawan
                  AND rating_customer IS NOT NULL
                  AND id_penugasan <> NEW.id_penugasan
                UNION ALL
                SELECT NEW.rating_customer
            ) x;

            UPDATE karyawan SET rating_rata_rata = v_avg_rating
            WHERE id_karyawan = NEW.id_karyawan;
        END IF;

    ELSIF NEW.status_tugas = 'Dibatalkan' AND OLD.status_tugas <> 'Dibatalkan' THEN
        UPDATE karyawan SET status_tersedia = TRUE WHERE id_karyawan = NEW.id_karyawan;
    END IF;

    RETURN NEW;
END;
$$;
