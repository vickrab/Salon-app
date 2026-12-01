from datetime import datetime, timedelta, timezone
import hashlib

from fastapi.testclient import TestClient
import pytest

from salon_pos.api import create_app
from salon_pos.auth import AuthService, hash_password, verify_password
from salon_pos.errors import Conflict, Invalid
from salon_pos.memory_repo import MemoryRepository
from salon_pos.service import SalonService


@pytest.fixture
def accounts():
    repo = MemoryRepository()
    repo.add_karyawan(2, "Siska")
    repo.add_karyawan(3, "Rina")
    auth = AuthService(repo)
    for username, role, employee_id in (("owner", "owner", None), ("siska", "employee", 2),
                                       ("rina", "employee", 3)):
        auth.create_account(username, "TestPassword123!", role, employee_id)
    return repo, auth


def test_password_salts_and_validation():
    password = "TestPassword123!"
    first, second = hash_password(password), hash_password(password)
    assert first != second and password not in first
    assert verify_password(password, first)
    assert not verify_password("wrong", first)
    assert not verify_password(password, "bad-hash")
    auth = AuthService(MemoryRepository())
    for username, secret, role, employee in (("ab", password, "owner", None),
            ("valid", "short", "owner", None), ("valid", password, "admin", None),
            ("valid", password, "employee", 99), ("valid", password, "owner", 1)):
        with pytest.raises(Invalid):
            auth.create_account(username, secret, role, employee)


def test_roles_registration_sessions_logout_and_expiry(accounts):
    repo, auth = accounts
    client = TestClient(create_app(SalonService(repo), manager_key="legacy-owner"))
    assert client.post("/auth/login", json={"username": "owner", "password": "wrong"}).status_code == 401
    headers = {}
    for username in ("owner", "siska", "rina"):
        response = client.post("/auth/login", json={"username": username.upper(), "password": "TestPassword123!"})
        assert response.status_code == 200
        body = response.json()
        assert "password_hash" not in body["user"]
        assert body["access_token"] not in repr(repo.sessions)
        headers[username] = {"Authorization": "Bearer " + body["access_token"]}
    assert client.get("/karyawan", headers=headers["owner"]).status_code == 200
    assert client.get("/karyawan", headers={**headers["siska"], "X-API-Key": "legacy-owner"}).status_code == 403
    assert client.get("/employee/me", headers=headers["owner"]).status_code == 403
    assert client.get("/employee/me", headers=headers["rina"]).json()["karyawan"]["id_karyawan"] == 3
    body = {"username": "customer", "password": "CustomerPassword123!"}
    assert client.post("/auth/register", json=body).status_code == 404
    repo.add_karyawan(4, "Dina")
    employee_body = {"username": "dina", "password": "DinaPassword123!", "id_karyawan": 4}
    assert client.post("/accounts/employees", json=employee_body).status_code == 401
    assert client.post("/accounts/employees", headers=headers["siska"], json=employee_body).status_code == 403
    assert client.post("/accounts/employees", headers=headers["owner"], json={**employee_body,"role":"owner"}).status_code == 422
    result = client.post("/accounts/employees", headers=headers["owner"], json=employee_body)
    assert result.status_code == 201 and result.json()["role"] == "employee"
    assert "password_hash" not in result.json()
    assert client.post("/accounts/employees", headers=headers["owner"], json=employee_body).status_code == 409
    assert client.get("/accounts/employees", headers=headers["siska"]).status_code == 403
    with pytest.raises(Invalid):
        auth.create_account("customer", "CustomerPassword123!", "customer")
    assert client.post("/auth/logout", headers=headers["owner"]).status_code == 200
    assert client.get("/auth/me", headers=headers["owner"]).status_code == 401
    token = headers["siska"]["Authorization"][7:]
    repo.sessions[hashlib.sha256(token.encode()).hexdigest()]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    assert client.get("/auth/me", headers=headers["siska"]).status_code == 401
    with pytest.raises(Conflict):
        auth.create_account("other-siska", "TestPassword123!", "employee", 2)


def test_login_limits_failed_attempts(accounts):
    repo, _ = accounts
    client = TestClient(create_app(SalonService(repo), manager_key="legacy-owner"))
    for _ in range(5):
        assert client.post("/auth/login", json={"username": "unknown", "password": "wrong"}).status_code == 401
    response = client.post("/auth/login", json={"username": "owner", "password": "TestPassword123!"})
    assert response.status_code == 429 and response.headers["Retry-After"] == "60"


def test_first_owner_setup_is_atomic_and_cannot_be_repeated():
    from concurrent.futures import ThreadPoolExecutor
    repo = MemoryRepository()
    auth = AuthService(repo)
    def create(index):
        try:
            return auth.create_account(f"owner{index}", "OwnerPassword123!", "owner", first_owner=True)
        except Conflict:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(create, range(2)))
    assert len([r for r in results if r]) == 1
    client = TestClient(create_app(SalonService(repo), manager_key="legacy"), client=("127.0.0.1", 50000))
    assert client.get("/auth/setup-status").json() == {"needs_owner": False}
    body = {"username":"another-owner", "password":"OwnerPassword123!"}
    assert client.post("/auth/setup-owner", json=body).status_code == 409
    assert client.post("/auth/setup-owner", json=body, headers={"Origin":"https://example.com"}).status_code == 403
    assert len(repo.list_users()) == 1


def test_legacy_customer_account_cannot_login_or_use_sessions():
    repo = MemoryRepository()
    user = repo.create_user("legacy-customer", hash_password("CustomerPassword123!"), "customer")
    auth = AuthService(repo)
    assert auth.login("legacy-customer", "CustomerPassword123!") is None
    token = "legacy-session-token"
    repo.create_session(hashlib.sha256(token.encode()).hexdigest(), user["id_user"], datetime.now(timezone.utc)+timedelta(hours=1))
    assert auth.session_user(token) is None


def test_initial_owner_setup_rejects_remote_clients():
    repo = MemoryRepository()
    client = TestClient(create_app(SalonService(repo)), client=("203.0.113.5", 50000))
    assert client.get("/auth/setup-status").json() == {"needs_owner": True}
    assert client.post("/auth/setup-owner", json={"username":"owner", "password":"OwnerPassword123!"}).status_code == 403
    assert repo.list_users() == []


def test_arrival_needs_only_contact_then_service_is_selected_later(accounts):
    repo, auth = accounts
    repo.add_karyawan(1, "Manager", role="Manager")
    repo.skills[2] = {1: "Senior"}
    repo.add_layanan(1, "Coloring", 1, 350000)
    client = TestClient(create_app(SalonService(repo), manager_key="legacy-owner"))
    owner = {"Authorization": "Bearer " + auth.login("owner", "TestPassword123!")["access_token"]}
    employee = {"Authorization": "Bearer " + auth.login("siska", "TestPassword123!")["access_token"]}
    body = {"nama_lengkap": "Customer datang", "no_hp": "081234567890"}
    assert client.post("/arrivals", json=body).status_code == 401
    assert client.post("/arrivals", headers=employee, json=body).status_code == 403
    assert client.post("/arrivals", headers=owner, json={**body,"no_hp":"invalid"}).status_code == 422
    result = client.post("/arrivals", headers=owner, json=body)
    assert result.status_code == 201 and result.json()["id_layanan"] is None
    assert client.post("/arrivals", headers=owner, json=body).status_code == 409
    assert len(repo.list_users()) == 3 and len(repo.customers) == 1
    assigned = client.post(f"/reservasi/{result.json()['id_reservasi']}/assign", headers=owner,
                           json={"id_manager":1,"id_layanan":1,"harga_disepakati":"350000"})
    assert assigned.status_code == 201 and assigned.json()["id_karyawan"] == 2
