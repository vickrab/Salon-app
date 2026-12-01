"""Jalankan backend permanen; kredensial hanya disimpan selama proses hidup."""
import argparse
from getpass import getpass
import os
from pathlib import Path

import psycopg2
from psycopg2.extensions import make_dsn



PATCHES = (
    "patch_trigger_rating.sql", "patch_v2_guard.sql",
    "patch_v3_booking.sql", "patch_v4_connected.sql", "patch_v5_accounts.sql", "patch_v6_live.sql", "patch_v7_customer_identity.sql",
    "patch_v8_employee_leave.sql", "patch_v9_history.sql",
)
BASE_TABLES = {
    "customers", "karyawan", "skills", "karyawan_skills", "layanan_salon",
    "reservasi_antrean", "transaksi_header", "detail_penugasan",
}


def database_error_message(error):
    # Klasifikasikan pesan libpq tanpa menampilkan DSN atau kredensial mentah.
    message = str(error).lower()
    if "password authentication failed" in message:
        return "Password PostgreSQL ditolak. Periksa username dan password database."
    if "no password supplied" in message:
        return "Password PostgreSQL belum diberikan."
    if "database" in message and "does not exist" in message:
        return ("Database tujuan tidak ditemukan. Periksa nama database; "
                "untuk setup baru, ikuti langkah restore backup_db_salon_pos.sql di README.")
    if "connection refused" in message or "timeout expired" in message:
        return "Server PostgreSQL tidak dapat dihubungi. Periksa service, host, dan port."
    if error.pgcode == "42501":
        return "User PostgreSQL tidak memiliki hak akses untuk operasi ini."
    return "Operasi database gagal. Periksa log PostgreSQL, hak akses, dan skema."


def database_dsn():
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    return make_dsn(
        host=input("Host [localhost]: ").strip() or "localhost",
        port=input("Port [5432]: ").strip() or "5432",
        dbname=input("Database [db_salon_pos]: ").strip() or "db_salon_pos",
        user=input("Username [postgres]: ").strip() or "postgres",
        password=os.getenv("PGPASSWORD") or getpass("Password PostgreSQL: "),
    )


def prepare_database(connection, migrate=False):
    with connection.cursor() as cur:
        cur.execute("SELECT current_schema()")
        if cur.fetchone()[0] != "public":
            raise ValueError("Launcher ini membutuhkan schema public.")
        cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        missing = BASE_TABLES - {row[0] for row in cur.fetchall()}
        if missing:
            raise ValueError("Tabel dasar belum lengkap: " + ", ".join(sorted(missing)) +
                             ". Siapkan DDL untuk database kosong sesuai README.")
        if migrate:
            # Patch memiliki batas transaksi sendiri; retry aman jika patch berikutnya gagal.
            for name in PATCHES:
                cur.execute((Path(__file__).parent / "sql" / name).read_text(encoding="utf-8"))
                connection.commit()
                print(f"Patch selesai: {name}")
        cur.execute("""SELECT table_name, column_name FROM information_schema.columns
                       WHERE table_schema = 'public'""")
        columns = set(cur.fetchall())
        required = {("detail_penugasan", "feedback"), ("reservasi_antrean", "unhandled"),
                    ("transaksi_header", "checkout_selesai"), ("transaksi_header", "live"),("reservasi_antrean", "id_layanan"),
                    ("reservasi_antrean", "token_hash"),
                    ("transaksi_header", "waktu_bayar"),
                    ("app_users", "password_hash"), ("app_sessions", "expires_at"),
                    ("karyawan_libur", "tanggal"), ("karyawan_libur", "diajukan_pada"),
                    ("history_edits", "sebelum"), ("reservasi_antrean", "alasan_tidak_terlayani"),
                    ("detail_penugasan", "edit_version")}
        if not required <= columns:
            raise ValueError("Patch aplikasi belum lengkap. Jalankan dengan --migrate.")
        cur.execute("SELECT to_regclass('public.customers_identity_key') IS NOT NULL")
        if not cur.fetchone()[0]:
            raise ValueError("Patch identitas customer belum lengkap. Jalankan dengan --migrate.")
        cur.execute("""SELECT tgname FROM pg_trigger
                       WHERE tgrelid = 'public.detail_penugasan'::regclass
                         AND tgenabled IN ('O', 'A') AND NOT tgisinternal""")
        if not {"trg_after_insert_penugasan", "trg_before_update_penugasan"} <= {
                row[0] for row in cur.fetchall()}:
            raise ValueError("Trigger penugasan belum aktif. Jalankan dengan --migrate.")
        cur.execute("SELECT EXISTS (SELECT 1 FROM karyawan WHERE role = 'Manager')")
        if not cur.fetchone()[0]:
            raise ValueError("Master karyawan belum memiliki Manager.")
        cur.execute("""SELECT l.nama_layanan FROM layanan_salon l WHERE NOT EXISTS (
                       SELECT 1 FROM karyawan_skills ks JOIN karyawan k USING (id_karyawan)
                       WHERE ks.id_skill = l.id_skill_dibutuhkan
                         AND k.role IN ('Stylist', 'Therapist'))""")
        uncovered = [row[0] for row in cur.fetchall()]
        if uncovered:
            print("Perhatian: layanan belum memiliki karyawan dengan skill sesuai: " +
                  ", ".join(uncovered) + ". Layanan tetap tampil, tetapi belum bisa ditugaskan.")
        cur.execute("SELECT count(*) FROM layanan_salon")
        if not cur.fetchone()[0]:
            print("Belum ada layanan. Owner dapat menambahkan layanan melalui Management > Layanan.")
        cur.execute("""SELECT id_karyawan, nama FROM karyawan
                       WHERE role IN ('Stylist', 'Therapist') ORDER BY id_karyawan""")
        return cur.fetchall()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Periksa kesiapan tanpa menjalankan server")
    parser.add_argument("--migrate", action="store_true", help="Terapkan patch pada tabel yang sudah ada")
    args = parser.parse_args()
    connection = None
    try:
        dsn = database_dsn()
        connection = psycopg2.connect(dsn, connect_timeout=5)
        prepare_database(connection, args.migrate)
        print("Database dan master data siap.")
        if args.check:
            return 0
        print("Pembuatan akun owner dan karyawan dilakukan melalui GUI.")
        os.environ["DATABASE_URL"] = dsn
    except (ValueError, psycopg2.Error) as error:
        print(str(error) if isinstance(error, ValueError) else
              database_error_message(error))
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nDibatalkan.")
        return 1
    finally:
        if connection is not None:
            connection.close()
    import uvicorn
    uvicorn.run("salon_pos.api:app", host="127.0.0.1", port=8000)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
