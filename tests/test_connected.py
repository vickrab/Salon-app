from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from salon_pos.api import create_app
from salon_pos.demo import create_demo_app
from salon_pos.errors import Conflict, Invalid
from salon_pos.service import SALON_TZ
from test_salon import make


OWNER = {"X-API-Key": "owner-demo"}
SARI = {"X-Employee-Key": "sari-demo"}
DEWI = {"X-Employee-Key": "dewi-demo"}


def onsite(client):
    result = client.post("/bookings", json=dict(nama_lengkap="Nia", no_hp="081234567890", id_layanan=1,
                                               tipe_kedatangan="Walk-in"))
    assert result.status_code == 201, result.text
    return result.json()


def test_complete_customer_owner_employee_payment_flow():
    client = TestClient(create_demo_app())
    booking = onsite(client)
    access = {"X-Booking-Token": booking["booking_token"]}
    path = f"/bookings/{booking['id_reservasi']}"
    assert client.get(path).status_code == 404
    assert client.get(path, headers={"X-Booking-Token": "wrong"}).status_code == 404
    assert client.get(path, headers=access).json()["status_antrean"] == "Menunggu"
    assigned = client.post(f"/reservasi/{booking['id_reservasi']}/assign", headers=OWNER,
                           json={"id_manager": 9, "harga_disepakati": "125000.00"})
    assert assigned.status_code == 201, assigned.text
    job = assigned.json()
    assert client.get(path, headers=access).json()["status_antrean"] == "Diproses"
    assert client.post(f"/reservasi/{booking['id_reservasi']}/assign", headers=OWNER,
                       json={"id_manager": 9, "harga_disepakati": 125000}).status_code == 409
    own = client.get("/employee/me", headers=SARI).json()
    assert len(own["pekerjaan"]) == 1 and own["total_komisi"] == 0
    assert client.get("/employee/me", headers=DEWI).json()["pekerjaan"] == []
    assert client.post(f"/employee/penugasan/{job['id_penugasan']}/selesai", headers=DEWI).status_code == 404
    payment = f"/transaksi/{job['id_transaksi']}/bayar"
    assert client.post(payment, headers=OWNER, json={"metode_pembayaran": "QRIS"}).status_code == 409
    assert client.post(f"/employee/penugasan/{job['id_penugasan']}/selesai", headers=SARI).status_code == 200
    rating = f"{path}/rating"
    payload = {"id_penugasan": job["id_penugasan"], "rating_customer": 5}
    assert client.post(rating, headers={"X-Booking-Token": "wrong"}, json=payload).status_code == 404
    assert client.post(rating, headers=access, json=payload).status_code == 200
    assert client.post(rating, headers=access, json=payload).status_code == 409
    own = client.get("/employee/me", headers=SARI).json()
    assert own["total_nilai"] == 125000 and own["total_komisi"] == 37500
    assert own["komisi_transaksi_lunas"] == 0
    assert client.post(payment, headers=OWNER, json={"metode_pembayaran": "QRIS"}).status_code == 200
    assert client.post(payment, headers=OWNER, json={"metode_pembayaran": "QRIS"}).status_code == 409
    status = client.get(path, headers=access).json()
    assert status["status_antrean"] == "Selesai"
    assert status["pekerjaan"][0]["status_pembayaran"] == "Lunas"
    assert "komisi_tercatat" not in status["pekerjaan"][0]
    assert client.get("/employee/me", headers=SARI).json()["komisi_transaksi_lunas"] == 37500
    today = datetime.now(SALON_TZ).date().isoformat()
    report = client.get("/laporan/keuangan", headers=OWNER, params={"start": today, "end": today}).json()
    assert report["total_pendapatan"] == 125000 and report["total_komisi"] == 37500
    employees = client.get("/karyawan", headers=OWNER).json()
    assert employees[0]["status_tersedia"] and employees[0]["akumulasi_nilai"] == 125000
    assert employees[0]["rating_rata_rata"] == 5


@pytest.mark.parametrize("path", ["/karyawan", "/reservasi", "/penugasan", "/layanan/1/rekomendasi",
                                   "/laporan/keuangan?start=2026-01-01&end=2026-12-31"])
def test_private_owner_data_not_visible_to_customer_or_employee(path):
    client = TestClient(create_demo_app())
    assert client.get(path).status_code == 401
    assert client.get(path, headers=SARI).status_code == 401
    assert client.get(path, headers=OWNER).status_code == 200


def test_production_requires_owner_key(monkeypatch):
    monkeypatch.delenv("MANAGER_API_KEY", raising=False)
    client = TestClient(create_app())
    assert client.get("/reservasi").status_code == 503
    assert client.get("/employee/me").status_code == 401


def test_cancel_job_updates_queue_and_cannot_be_paid():
    client = TestClient(create_demo_app())
    booking = onsite(client)
    job = client.post(f"/reservasi/{booking['id_reservasi']}/assign", headers=OWNER,
                      json={"id_manager": 9, "harga_disepakati": 100000}).json()
    assert client.post(f"/penugasan/{job['id_penugasan']}/batal", headers=OWNER).status_code == 200
    status = client.get(f"/bookings/{booking['id_reservasi']}", headers={"X-Booking-Token": booking["booking_token"]}).json()
    assert status["status_antrean"] == "Batal"
    assert client.post(f"/transaksi/{job['id_transaksi']}/bayar", headers=OWNER,
                       json={"metode_pembayaran": "Tunai"}).status_code == 409
    assert client.get("/employee/me", headers=SARI).json()["total_komisi"] == 0


def test_onsite_retry_does_not_duplicate_waiting_customer():
    client = TestClient(create_demo_app())
    booking = onsite(client)
    response = client.post("/bookings", json={"nama_lengkap": "Nia", "no_hp": "081234567890",
                                              "id_layanan": 1, "tipe_kedatangan": "Walk-in"})
    assert response.status_code == 409
    client.post(f"/reservasi/{booking['id_reservasi']}/batal", headers=OWNER)
    assert onsite(client)["id_reservasi"] != booking["id_reservasi"]


def test_transaction_integrity_and_reporting_on_payment_day():
    repo, service = make()
    first = service.assign(1, 9, 1, 150000)
    transaction_id = first["id_transaksi"]
    with pytest.raises(Invalid):
        service.assign(999, 9, 1, 50000, id_transaksi=transaction_id)
    second = service.assign(1, 9, 1, 50000, id_transaksi=transaction_id)
    service.batal(second["id_penugasan"])
    service.selesai(first["id_penugasan"], 4)
    repo.transaksi[transaction_id]["waktu_transaksi"] -= timedelta(days=40)
    service.bayar(transaction_id, "Tunai")
    today = datetime.now(SALON_TZ).date()
    assert service.laporan("keuangan", today, today)["total_pendapatan"] == 150000
    with pytest.raises(Conflict):
        service.assign(1, 9, 1, 10000, id_transaksi=transaction_id)
    assert repo.transaksi[transaction_id]["total_tagihan"] == 150000


@pytest.mark.parametrize("price", ["NaN", "Infinity", "-1", "0", "1.001", "10000000000"])
def test_money_validation(price):
    _, service = make()
    with pytest.raises(Invalid):
        service.assign(1, 9, 1, Decimal(price))
