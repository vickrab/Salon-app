"""Optional integration test. Use an isolated PostgreSQL database, never production."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import os
from pathlib import Path
from uuid import uuid4

import psycopg2
from psycopg2.extensions import make_dsn
import pytest

from salon_pos.errors import Conflict
from salon_pos.repository import PostgresRepository
from salon_pos.service import SALON_TZ, SalonService


@pytest.fixture
def pg_repo():
    dsn = os.getenv("SALON_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("SALON_TEST_DATABASE_URL not configured")
    schema = "booking_test_" + uuid4().hex
    root = Path(__file__).resolve().parents[1]
    conn = psycopg2.connect(dsn)
    conn.autocommit = True
    try:
        with conn.cursor() as cursor:
            cursor.execute(f'CREATE SCHEMA "{schema}"')
            cursor.execute(f'SET search_path TO "{schema}"')
            cursor.execute((root / "DDL - CREATE TABLE.sql").read_text(encoding="utf-8-sig"))
            cursor.execute("INSERT INTO customers (nama_lengkap, no_hp) VALUES ('Legacy','08111111111')")
            cursor.execute("""INSERT INTO reservasi_antrean (id_customer, waktu_booking, tipe_kedatangan)
                              VALUES (1, '2026-01-01 10:00', 'Walk-in')""")
            for _ in range(2):
                cursor.execute((root / "sql/patch_v3_booking.sql").read_text(encoding="utf-8"))
            cursor.execute((root / "sql/patch_v2_guard.sql").read_text(encoding="utf-8").replace("public.", schema + "."))
            for _ in range(2):
                cursor.execute((root / "sql/patch_v4_connected.sql").read_text(encoding="utf-8"))
                cursor.execute((root / "sql/patch_v5_accounts.sql").read_text(encoding="utf-8"))
                cursor.execute((root / "sql/patch_v6_live.sql").read_text(encoding="utf-8"))
                cursor.execute((root / "sql/patch_v7_customer_identity.sql").read_text(encoding="utf-8"))
                cursor.execute((root / "sql/patch_v8_employee_leave.sql").read_text(encoding="utf-8"))
                cursor.execute((root / "sql/patch_v9_history.sql").read_text(encoding="utf-8"))
            cursor.execute("INSERT INTO skills (nama_skill) VALUES ('Potong')")
            cursor.execute("""INSERT INTO layanan_salon
                              (nama_layanan, kategori, id_skill_dibutuhkan, harga_dasar, estimasi_durasi_menit)
                              VALUES ('Potong','Rambut',1,75000,30)""")
            cursor.execute("""INSERT INTO karyawan (id_karyawan, nama, kontak, role) VALUES
                           (1,'Sari','0811','Stylist'), (2,'Dewi','0812','Stylist'), (9,'Owner','0819','Manager')""")
            cursor.execute("INSERT INTO karyawan_skills (id_karyawan,id_skill) VALUES (1,1),(2,1)")
        yield PostgresRepository(make_dsn(dsn, options=f"-csearch_path={schema}"))
    finally:
        with conn.cursor() as cursor:
            cursor.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        conn.close()


def test_pg_migration_booking_concurrency_and_rollback(pg_repo):
    old = pg_repo.list_reservasi()
    assert len(old) == 1 and old[0]["id_layanan"] is None
    service = SalonService(pg_repo)
    when = datetime.now(SALON_TZ) + timedelta(days=1)

    def submit(_):
        try:
            return service.booking("Nia", "081234567890", 1, when)
        except Conflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, range(2)))
    assert sum(r is not None for r in results) == 1
    row = next(r for r in results if r)
    assert pg_repo.list_reservasi()[-1]["nama_layanan"] == "Potong"
    assert pg_repo._one("SELECT count(*) AS n FROM customers")["n"] == 2
    assert pg_repo.cancel_booking(row["id_reservasi"])["status_antrean"] == "Batal"
    with pytest.raises(Conflict):
        pg_repo.cancel_booking(row["id_reservasi"])
    assert service.booking("Nia", "081234567890", 1, when)["status_antrean"] == "Menunggu"

    with pytest.raises(psycopg2.IntegrityError):
        pg_repo.create_booking("Rollback", "+6289999999999", 999, when.replace(tzinfo=None))
    assert pg_repo._one("SELECT count(*) AS n FROM customers WHERE nama_lengkap='Rollback'")["n"] == 0


def test_pg_full_assignment_payment_and_duplicate_assignment(pg_repo):
    service = SalonService(pg_repo)
    booking = service.booking("Nia", "081234567890", 1, tipe="Walk-in")

    def assign(_):
        try:
            return service.assign_booking(booking["id_reservasi"], 9, 125000)
        except Conflict:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(assign, range(2)))
    assert sum(r is not None for r in results) == 1
    job = next(r for r in results if r)
    assert service.booking_status(booking["id_reservasi"], booking["booking_token"])["status_antrean"] == "Diproses"
    with pytest.raises(Conflict):
        service.bayar(job["id_transaksi"], "QRIS")
    service.employee_finish(job["id_karyawan"], job["id_penugasan"])
    service.rate_booking(booking["id_reservasi"], booking["booking_token"], job["id_penugasan"], 5)
    with pytest.raises(Conflict):
        service.rate_booking(booking["id_reservasi"], booking["booking_token"], job["id_penugasan"], 4)
    dashboard = service.employee_dashboard(job["id_karyawan"])
    assert dashboard["total_komisi"] == 37500
    assert dashboard["karyawan"]["rating_rata_rata"] == 5
    assert dashboard["karyawan"]["status_tersedia"]
    pg_repo._all("UPDATE transaksi_header SET waktu_transaksi=waktu_transaksi - INTERVAL '40 days' WHERE id_transaksi=%s RETURNING *", (job["id_transaksi"],))
    service.bayar(job["id_transaksi"], "QRIS")
    today = datetime.now(SALON_TZ).date()
    assert service.laporan("keuangan", today, today)["total_pendapatan"] == 125000
    assert service.booking_status(booking["id_reservasi"], booking["booking_token"])["status_antrean"] == "Selesai"
    with pytest.raises(Conflict):
        service.assign(booking["id_customer"], 9, 1, 10000, id_transaksi=job["id_transaksi"])


def test_pg_cancel_closes_transaction_and_keeps_commission_zero(pg_repo):
    service = SalonService(pg_repo)
    booking = service.booking("Nia", "081234567890", 1, tipe="Walk-in")
    job = service.assign_booking(booking["id_reservasi"], 9, 125000)
    service.batal(job["id_penugasan"])
    assert pg_repo.get_reservasi(booking["id_reservasi"])["status_antrean"] == "Batal"
    assert service.employee_dashboard(job["id_karyawan"])["total_komisi"] == 0
    with pytest.raises(Conflict):
        service.bayar(job["id_transaksi"], "Tunai")
