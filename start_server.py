"""Jalankan backend permanen; kredensial hanya disimpan selama proses hidup."""
import argparse
from getpass import getpass
import json
import os
from pathlib import Path

import psycopg2
from psycopg2.extensions import make_dsn


PATCHES = (
    "patch_trigger_rating.sql", "patch_v2_guard.sql",
    "patch_v3_booking.sql", "patch_v4_connected.sql",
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
        return "Database tujuan tidak ditemukan. Periksa nama database."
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
        required = {("reservasi_antrean", "id_layanan"),
                    ("reservasi_antrean", "token_hash"),
                    ("transaksi_header", "waktu_bayar")}
        if not required <= columns:
            raise ValueError("Patch booking belum lengkap. Jalankan dengan --migrate.")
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
            raise ValueError("Layanan belum memiliki karyawan dengan skill sesuai: " +
                             ", ".join(uncovered))
        cur.execute("SELECT count(*) FROM layanan_salon")
        if not cur.fetchone()[0]:
            raise ValueError("Master layanan masih kosong.")
        cur.execute("""SELECT id_karyawan, nama FROM karyawan
                       WHERE role IN ('Stylist', 'Therapist') ORDER BY id_karyawan""")
        return cur.fetchall()


def configure_keys(employees):
    owner = os.getenv("MANAGER_API_KEY") or getpass("Buat/masukkan kunci owner: ")
    if not owner.strip():
        raise ValueError("Kunci owner tidak boleh kosong.")
    raw = os.getenv("EMPLOYEE_API_KEYS")
    keys = json.loads(raw) if raw else {
        str(employee_id): getpass(f"Kunci karyawan {employee_id} ({name}): ")
        for employee_id, name in employees
    }
    if (not isinstance(keys, dict) or set(keys) != {str(row[0]) for row in employees}
            or any(not isinstance(key, str) or not key.strip() for key in keys.values())):
        raise ValueError("EMPLOYEE_API_KEYS harus memuat kunci untuk setiap Stylist/Therapist.")
    if len(set(keys.values()) | {owner}) != len(keys) + 1:
        raise ValueError("Kunci owner dan setiap karyawan harus berbeda.")
    os.environ["MANAGER_API_KEY"] = owner
    os.environ["EMPLOYEE_API_KEYS"] = json.dumps(keys)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Periksa kesiapan tanpa menjalankan server")
    parser.add_argument("--migrate", action="store_true", help="Terapkan patch pada tabel yang sudah ada")
    args = parser.parse_args()
    connection = None
    try:
        dsn = database_dsn()
        connection = psycopg2.connect(dsn, connect_timeout=5)
        employees = prepare_database(connection, args.migrate)
        print("Database dan master data siap.")
        if args.check:
            return 0
        configure_keys(employees)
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
