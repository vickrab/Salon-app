import httpx
import pytest

from salon_pos.client import SalonApi


def test_customer_never_sends_owner_key(monkeypatch):
    monkeypatch.setenv("MANAGER_API_KEY", "secret")
    monkeypatch.setenv("SALON_API_URL", "http://localhost:8000/")
    calls = []

    def request(method, url, **kwargs):
        calls.append((url, kwargs["headers"]))
        return httpx.Response(200, json=[])

    monkeypatch.setattr(httpx, "request", request)
    assert SalonApi().request("GET", "/layanan") == []
    assert SalonApi(owner=True).request("GET", "/reservasi") == []
    assert calls == [("http://localhost:8000/layanan", {}),
                     ("http://localhost:8000/reservasi", {"X-API-Key": "secret"})]


@pytest.mark.parametrize("status,payload,expected", [
    (401, {"detail": "API key manager tidak valid"}, "API key manager"),
    (422, {"detail": [{"loc": ["body", "nama_lengkap"], "msg": "Field required"}]}, "nama_lengkap"),
    (500, {"detail": "private database info"}, "Server bermasalah"),
])
def test_api_errors_are_readable(monkeypatch, status, payload, expected):
    monkeypatch.setattr(httpx, "request", lambda *args, **kwargs: httpx.Response(status, json=payload))
    with pytest.raises(ValueError, match=expected):
        SalonApi().request("POST", "/bookings", json={})


def test_network_error_warns_about_unknown_submission(monkeypatch):
    def request(*args, **kwargs):
        raise httpx.ReadTimeout("timeout")
    monkeypatch.setattr(httpx, "request", request)
    with pytest.raises(ValueError, match="memeriksa antrean"):
        SalonApi().request("POST", "/bookings", json={})
