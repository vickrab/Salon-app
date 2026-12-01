"""Verify the checked-in backup against the existing backend and desktop views."""
from datetime import date
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4

import psycopg2
from psycopg2 import sql
from psycopg2.extensions import make_dsn, parse_dsn
import pytest
from fastapi.testclient import TestClient

from app import SalonApp
from salon_pos.api import create_app
from salon_pos.repository import PostgresRepository
from salon_pos.service import SalonService
from start_server import PATCHES
from test_booking_gui import LocalApi, settle


@pytest.fixture
def backup_client():
    dsn = os.getenv("SALON_TEST_DATABASE_URL")
    psql = shutil.which("psql")
    if not dsn or not psql:
        pytest.skip("Backup test requires SALON_TEST_DATABASE_URL and psql on PATH")
    root = Path(__file__).resolve().parents[1]
    schema = "backup_test_" + uuid4().hex
    conn = psycopg2.connect(dsn)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        dump = (root / "backup_db_salon_pos.sql").read_text(encoding="utf-8")
        # Restore into an isolated schema with the test role owning its objects.
        dump = dump.replace("public.", schema + ".").replace("OWNER TO postgres", "OWNER TO CURRENT_USER")
        params = parse_dsn(dsn)
        environment = os.environ.copy()
        environment["PGPASSWORD"] = params.pop("password", os.getenv("PGPASSWORD", ""))
        result = subprocess.run(
            [psql, "-X", "-w", "--single-transaction", "-v", "ON_ERROR_STOP=1",
             "--dbname", make_dsn(**params)],
            input=dump, text=True, capture_output=True, env=environment, timeout=30,
        )
        assert result.returncode == 0, "Backup restore failed: " + result.stderr
        with conn.cursor() as cur:
            cur.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
            for name in PATCHES:
                cur.execute((root / "sql" / name).read_text(encoding="utf-8")
                            .replace("public.", schema + "."))
        repo = PostgresRepository(make_dsn(dsn, options=f"-csearch_path={schema}"))
        with TestClient(create_app(SalonService(repo), manager_key="owner-test",
                                  employee_keys={"2": "siska-test", "3": "rina-test"}), client=("127.0.0.1", 50000)) as client:
            client.auth_repo = repo
            yield client
    finally:
        with conn.cursor() as cur:
            cur.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
        conn.close()


def test_backup_legacy_data_and_booking_lifecycle(backup_client):
    client = backup_client
    owner = {"X-API-Key": "owner-test"}
    siska = {"X-Employee-Key": "siska-test"}
    staff = client.get("/karyawan", headers=owner).json()
    assert [(r["id_karyawan"], r["nama"]) for r in staff] == [(1, "Budi (Manager)"), (2, "Siska"), (3, "Rina")]
    legacy = client.get("/penugasan", headers=owner).json()
    assert len(legacy) == 1 and legacy[0]["status_pembayaran"] == "Lunas"
    assert float(legacy[0]["komisi_tercatat"]) == 122500
    receipt = client.post("/bookings", json={"nama_lengkap": "Uji backup", "no_hp": "081234567890",
                          "id_layanan": 1, "tipe_kedatangan": "Walk-in"}).json()
    booking_id = receipt["id_reservasi"]
    response = client.post(f"/reservasi/{booking_id}/assign", headers=owner,
                           json={"id_manager": 1, "harga_disepakati": "350000"})
    assert response.status_code == 201, response.text
    job = response.json()
    assert job["id_karyawan"] == 2  # Siska has the smaller historical accumulation.
    assert client.post(f"/employee/penugasan/{job['id_penugasan']}/selesai", headers=siska).status_code == 200
    access = {"X-Booking-Token": receipt["booking_token"]}
    assert client.post(f"/bookings/{booking_id}/rating", headers=access,
                       json={"id_penugasan": job["id_penugasan"], "rating_customer": 5}).status_code == 200
    assert client.post(f"/transaksi/{job['id_transaksi']}/bayar", headers=owner,
                       json={"metode_pembayaran": "QRIS"}).status_code == 200
    assert client.get(f"/bookings/{booking_id}", headers=access).json()["status_antrean"] == "Selesai"
    dashboard = client.get("/employee/me", headers=siska).json()
    assert float(dashboard["total_komisi"]) == 122500
    assert float(dashboard["karyawan"]["akumulasi_nilai"]) == 800000
    next_candidate = client.get("/layanan/1/rekomendasi", headers=owner).json()
    assert next_candidate["rekomendasi"]["id_karyawan"] == 3
    report = client.get("/laporan/keuangan", headers=owner,
                        params={"start": "2026-01-01", "end": date.today().isoformat()}).json()
    assert float(report["total_pendapatan"]) == 700000
    assert float(report["total_komisi"]) == 245000
    assert client.get("/penugasan", headers=owner).json()[-1] == legacy[0]


def test_three_views_load_existing_backup(backup_client, tk_gc):
    for role, headers in (("owner", {"X-API-Key": "owner-test"}),
                          ("employee", {"X-Employee-Key": "rina-test"}), ("customer", {})):
        app = SalonApp(customer=role == "customer", employee=role == "employee",
                       api=LocalApi(backup_client, headers))
        try:
            app.withdraw()
            if role == "owner":
                page = app.pages["Live"]
                settle(app, page)
                assert len(page.services) == 1
            elif role == "employee":
                page = app.pages["Income"]
                settle(app, page)
                assert "Rina" in page.summary.cget("text")
                assert len(page.entries) == 1
            else:
                page = app.pages["Booking"]
                settle(app, page)
                assert "Full Hair Coloring" in page.service.get()
            assert not page.message.cget("text")
        finally:
            app.destroy()


def test_postgres_accounts_sessions_and_restart(backup_client):
    from salon_pos.auth import AuthService
    from salon_pos.errors import Conflict
    client = backup_client
    repo = client.auth_repo
    auth = AuthService(repo)
    auth.create_account("owner", "OwnerTestPassword123!", "owner")
    auth.create_account("siska", "SiskaTestPassword123!", "employee", 2)
    with pytest.raises(Conflict):
        auth.create_account("siska-other", "TestPassword123!", "employee", 2)
    response = client.post("/auth/login", json={"username": "siska", "password": "SiskaTestPassword123!"})
    assert response.status_code == 200
    token = response.json()["access_token"]
    new_repo = PostgresRepository(repo.dsn)
    assert AuthService(new_repo).session_user(token)["id_karyawan"] == 2
    headers = {"Authorization": "Bearer " + token}
    assert client.get("/employee/me", headers=headers).json()["karyawan"]["nama"] == "Siska"
    assert client.get("/karyawan", headers=headers).status_code == 403
    stored = new_repo.get_user("siska")
    assert stored["password_hash"].startswith("pbkdf2_sha256$")
    assert "SiskaTestPassword123!" not in stored["password_hash"]
    assert client.post("/auth/logout", headers=headers).status_code == 200
    assert AuthService(new_repo).session_user(token) is None


def test_gui_creates_accounts_and_customer_in_postgres(backup_client, monkeypatch, tk_gc):
    from test_login_gui import exercise_gui_setup
    exercise_gui_setup(backup_client, backup_client.auth_repo, monkeypatch)
    fresh = PostgresRepository(backup_client.auth_repo.dsn)
    assert fresh.get_user("studio-owner")["role"] == "owner"
    assert fresh.get_user("siska")["id_karyawan"] == 2
    customers = fresh.list_reservasi()
    assert customers[0]["nama_lengkap"] == "Customer Onsite"
    assert customers[0]["no_hp"] == "+6281234567890"
    assert customers[0]["id_layanan"] == 1
    assert {u["role"] for u in fresh.list_users()} == {"owner", "employee"}
    ongoing = SalonService(fresh).ongoing()
    assert len(ongoing) == 1 and ongoing[0]["layanan"][0]["id_karyawan"] == 2


def test_postgres_only_one_first_owner_can_be_created(backup_client):
    from salon_pos.auth import AuthService
    from salon_pos.errors import Conflict
    repo = backup_client.auth_repo
    def create(index):
        try:
            return AuthService(PostgresRepository(repo.dsn)).create_account(
                f"owner{index}", "OwnerPassword123!", "owner", first_owner=True)
        except Conflict:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(create, range(2)))
    assert len([r for r in results if r]) == 1
    assert len(repo.list_users()) == 1


def test_live_flow_restored_postgres(backup_client):
    from test_live import exercise_live
    assert SalonService(backup_client.auth_repo).dashboard()["pendapatan"] == 350000
    exercise_live(backup_client)
    fresh = PostgresRepository(backup_client.auth_repo.dsn)
    rows = fresh.list_penugasan()
    assert any(r.get("feedback") == "Warna sesuai" for r in rows)
    assert sum(1 for r in fresh.list_reservasi() if r["unhandled"]) == 1


def test_live_gui_restored_postgres(backup_client,tk_gc):
    from test_live import owner_headers
    from test_connected_gui import exercise_live_gui
    exercise_live_gui(backup_client,owner_headers(backup_client))


def test_live_confirmation_race_has_one_winner(backup_client):
    from salon_pos.errors import Conflict
    repo = backup_client.auth_repo
    def attempt(index):
        try:
            return SalonService(PostgresRepository(repo.dsn)).live_register(f"Race {index}",None,1,2)
        except Conflict:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt,range(2)))
    assert sum(r is not None for r in results) == 1
    assert len(SalonService(repo).ongoing()) == 1
    assert len(repo.list_customers()) == 2  # backup customer + the winner, no orphan loser


def test_live_checkout_race_never_doubles_payment_or_commission(backup_client):
    from salon_pos.errors import Conflict
    repo = backup_client.auth_repo
    svc = SalonService(repo)
    job = svc.live_register("Checkout race",None,1,2)
    def attempt(operation):
        try:
            return operation()
        except Conflict:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt,[lambda: SalonService(PostgresRepository(repo.dsn)).live_pay(job["id_transaksi"],"Debit")]*2))
    assert sum(r is not None for r in results) == 1
    reviews = [{"id_penugasan":job["id_penugasan"],"rating":4}]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt,[lambda: SalonService(PostgresRepository(repo.dsn)).live_close(job["id_transaksi"],reviews)]*2))
    assert sum(r is not None for r in results) == 1
    person = next(k for k in repo.list_karyawan() if k["id_karyawan"] == 2)
    assert person["akumulasi_nilai"] == 800000 and person["status_tersedia"]
    assert repo.list_penugasan(id_karyawan=2)[0]["komisi_tercatat"] == 122500


def test_customer_identity_postgres_and_simultaneous_visits(backup_client):
    from test_live import exercise_customer_identity
    first = exercise_customer_identity(backup_client)
    repo = backup_client.auth_repo
    assert next(c for c in PostgresRepository(repo.dsn).list_customers() if c["id_customer"] == first)["email"] == "nia@example.com"
    def visit(index):
        return SalonService(PostgresRepository(repo.dsn)).live_register(
            "Concurrent Email",None,1,unhandled=True,alasan="Tidak tersedia slot",email="same@example.com")["id_customer"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(visit,range(2)))
    assert ids[0] == ids[1]
    assert len([c for c in repo.list_customers() if c["email"] == "same@example.com"]) == 1
    legacy = repo.list_customers()[0]
    again = repo.find_or_create_customer(legacy["nama_lengkap"],legacy["no_hp"],legacy["email"])
    assert again["id_customer"] == legacy["id_customer"]


def test_duplicate_customer_migration_preserves_history_and_old_records(backup_client):
    repo = backup_client.auth_repo
    original = repo.list_customers()[0]
    jobs_before = repo.list_penugasan()
    with repo._cur() as cur:
        cur.execute("DROP INDEX customers_identity_key")
        cur.execute("INSERT INTO customers(nama_lengkap,no_hp,email) VALUES (%s,%s,%s) RETURNING id_customer",
            (original["nama_lengkap"],original["no_hp"],original["email"]))
        duplicate = cur.fetchone()["id_customer"]
        cur.execute("UPDATE transaksi_header SET id_customer=%s WHERE id_customer=%s",(duplicate,original["id_customer"]))
        cur.execute("INSERT INTO reservasi_antrean(id_customer,waktu_booking,tipe_kedatangan) VALUES (%s,LOCALTIMESTAMP,'Walk-in')",(duplicate,))
    script = (Path(__file__).resolve().parents[1]/"sql/patch_v7_customer_identity.sql").read_text(encoding="utf-8")
    for _ in range(2):
        with repo._cur() as cur:
            cur.execute(script)
    assert len(repo.list_customers()) == 1
    assert repo.list_customers()[0]["id_customer"] == original["id_customer"]
    jobs_after = repo.list_penugasan()
    assert jobs_after == jobs_before
    assert repo.list_reservasi()[0]["id_customer"] == original["id_customer"]
    with repo._cur() as cur:
        cur.execute("SELECT merged_into FROM customers WHERE id_customer=%s",(duplicate,))
        assert cur.fetchone()["merged_into"] == original["id_customer"]


def test_employee_income_and_feedback_with_postgres(backup_client,tk_gc):
    from test_employee_gui import exercise_employee_gui
    exercise_employee_gui(backup_client)
