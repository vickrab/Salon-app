from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from salon_pos.api import create_app
from salon_pos.demo import create_demo_app
from salon_pos.memory_repo import MemoryRepository
from salon_pos.service import SALON_TZ, SalonService


@pytest.fixture
def booking_api(monkeypatch):
    monkeypatch.setenv("MANAGER_API_KEY", "owner-test")
    repo = MemoryRepository()
    repo.add_layanan(1, "Potong", 1)
    return TestClient(create_app(SalonService(repo))), repo


def body():
    return dict(nama_lengkap="  Nia  ", no_hp="0812-3456-7890", id_layanan=1,
                waktu_booking=(datetime.now(SALON_TZ) + timedelta(days=1)).replace(
                    second=0, microsecond=0).isoformat(), catatan_request="  Rambut pendek  ")


def test_customer_booking_owner_queue_and_cancel(booking_api):
    client, repo = booking_api
    result = client.post("/bookings", json=body())
    assert result.status_code == 201
    receipt = result.json()
    assert set(receipt) == {"id_reservasi", "status_antrean", "id_layanan", "waktu_booking", "booking_token"}
    assert receipt["status_antrean"] == "Menunggu"
    assert receipt["waktu_booking"].endswith("+07:00")
    assert client.get("/reservasi").status_code == 401
    headers = {"X-API-Key": "owner-test"}
    rows = client.get("/reservasi", params={"status": "Menunggu"}, headers=headers).json()
    assert len(rows) == 1
    assert rows[0]["nama_lengkap"] == "Nia"
    assert rows[0]["no_hp"] == "+6281234567890"
    assert rows[0]["nama_layanan"] == "Potong"
    assert rows[0]["catatan_request"] == "Rambut pendek"
    endpoint = f"/reservasi/{receipt['id_reservasi']}/batal"
    assert client.post(endpoint).status_code == 401
    assert client.post(endpoint, headers=headers).json()["status_antrean"] == "Batal"
    assert client.post(endpoint, headers=headers).status_code == 409
    assert client.get("/reservasi?status=Menunggu", headers=headers).json() == []
    assert client.post("/reservasi/999/batal", headers=headers).status_code == 404
    assert client.post("/bookings", json=body()).status_code == 201
    assert len(repo.customers) == 1


def test_duplicate_phone_and_timezone_normalized(booking_api):
    client, repo = booking_api
    request = body()
    assert client.post("/bookings", json=request).status_code == 201
    request["no_hp"] = "+62 812 3456 7890"
    request["waktu_booking"] = datetime.fromisoformat(request["waktu_booking"]).astimezone(timezone.utc).isoformat()
    assert client.post("/bookings", json=request).status_code == 409
    assert len(repo.customers) == len(repo.reservasi) == 1


@pytest.mark.parametrize("changes,code", [
    ({"nama_lengkap": "   "}, 422), ({"nama_lengkap": "A" * 101}, 422),
    ({"no_hp": "not a phone"}, 422), ({"no_hp": "081"}, 422),
    ({"id_layanan": 999}, 404), ({"id_layanan": 0}, 422),
    ({"waktu_booking": "2020-01-01T10:00:00+07:00"}, 422),
    ({"waktu_booking": "invalid"}, 422), ({"catatan_request": "x" * 1001}, 422),
])
def test_invalid_booking_does_not_write(booking_api, changes, code):
    client, repo = booking_api
    assert client.post("/bookings", json={**body(), **changes}).status_code == code
    assert not repo.customers and not repo.reservasi


def test_naive_time_is_salon_time_and_queue_sorted(booking_api):
    client, repo = booking_api
    later = datetime.now(SALON_TZ).replace(tzinfo=None, second=0, microsecond=0) + timedelta(days=3)
    first = client.post("/bookings", json={**body(), "waktu_booking": later.isoformat()}).json()
    earlier = client.post("/bookings", json=body()).json()
    headers = {"X-API-Key": "owner-test"}
    rows = client.get("/reservasi", headers=headers).json()
    assert [r["id_reservasi"] for r in rows] == [earlier["id_reservasi"], first["id_reservasi"]]
    assert repo.reservasi[first["id_reservasi"]]["waktu_booking"] == later
    repo.update_reservasi(first["id_reservasi"], "Diproses")
    assert client.post(f"/reservasi/{first['id_reservasi']}/batal", headers=headers).status_code == 409
    assert client.get("/reservasi?status=invalid", headers=headers).status_code == 422


def test_legacy_customer_lookup_and_reservation_require_owner(booking_api):
    client, _ = booking_api
    assert client.post("/customers", json={"nama_lengkap": "Nia", "no_hp": "081234567890"}).status_code == 401
    assert client.post("/reservasi", json={"id_customer": 1, "waktu_booking": body()["waktu_booking"],
                                           "tipe_kedatangan": "Booking"}).status_code == 401


def test_demo_supports_booking(monkeypatch):
    monkeypatch.delenv("MANAGER_API_KEY", raising=False)
    client = TestClient(create_demo_app())
    assert len(client.get("/layanan").json()) == 2
    assert client.post("/bookings", json=body()).status_code == 201
    response = client.get("/reservasi", headers={"X-API-Key": "owner-demo"})
    assert response.status_code == 200 and len(response.json()) == 1
