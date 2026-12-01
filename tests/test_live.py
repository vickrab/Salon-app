from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
import pytest

from salon_pos.api import create_app
from salon_pos.auth import AuthService
from salon_pos.memory_repo import MemoryRepository
from salon_pos.service import SalonService


@pytest.fixture
def live_client():
    repo = MemoryRepository()
    repo.add_karyawan(1,"Manager",role="Manager")
    repo.add_karyawan(2,"Siska",akumulasi=450000,skills={1:"Senior"})
    repo.add_karyawan(3,"Rina",akumulasi=650000,skills={1:"Senior"})
    repo.add_karyawan(4,"No skill",akumulasi=0,skills={2:"Senior"})
    repo.add_layanan(1,"Coloring",1,350000)
    client = TestClient(create_app(SalonService(repo)),client=("127.0.0.1",50000))
    client.auth_repo = repo
    yield client
    client.close()


def owner_headers(client):
    response = client.post("/auth/setup-owner",json={"username":"owner","password":"OwnerTest123!"})
    assert response.status_code == 201,response.text
    return {"Authorization":"Bearer " + response.json()["access_token"]}


def exercise_live(client):
    headers = owner_headers(client)
    def get(path, **kwargs):
        response = client.get(path,headers=headers,**kwargs)
        assert response.status_code == 200,response.text
        return response.json()
    def post(path,body,status=200):
        response = client.post(path,headers=headers,json=body)
        assert response.status_code == status,response.text
        return response.json()
    manager = post("/accounts/employees",{"username":"manager","password":"ManagerTest123!","id_karyawan":1},201)
    assert manager["role"] == "manager"
    before = get("/dashboard")
    body = {"nama_lengkap":"Ayu tanpa HP","id_layanan":1}
    preview = post("/live/preview",body)
    assert preview["karyawan"]["id_karyawan"] == 2
    assert Decimal(preview["layanan"]["harga_dasar"]) == 350000
    job = post("/live",dict(body,id_karyawan=2),201)
    transaction = job["id_transaksi"]
    assert len(get("/live")) == 1
    post("/live",dict(body,id_karyawan=2),409)
    # A name without a phone must not merge into another anonymous contact.
    post("/live",dict(body,nama_lengkap="Tidak terlayani",unhandled=True,alasan="Tidak tersedia slot"),201)
    assert len(get("/management/customers",params={"q":"tanpa HP"})) == 1
    people = get("/management/customers",params={"q":"Tidak terlayani"})
    assert len(people) == 1 and people[0]["no_hp"] is None
    assert get("/dashboard")["unhandled"] == before["unhandled"] + 1
    post(f"/penugasan/{job['id_penugasan']}/selesai",{},409)
    review = {"reviews":[{"id_penugasan":job["id_penugasan"],"rating":5,"feedback":"Warna sesuai"}]}
    post(f"/live/{transaction}/close",review,409)
    post(f"/live/{transaction}/pay",{"metode":"QRIS"})
    post(f"/live/{transaction}/pay",{"metode":"Debit"},409)
    assert get("/live")[0]["status_pembayaran"] == "Lunas"
    assert not next(k for k in get("/karyawan") if k["id_karyawan"] == 2)["status_tersedia"]
    bad_review = {"reviews":[{"id_penugasan":999999,"rating":5}]}
    post(f"/live/{transaction}/close",bad_review,422)
    post(f"/live/{transaction}/close",review)
    post(f"/live/{transaction}/close",review,409)
    assert get("/live") == []
    staff = next(k for k in get("/karyawan") if k["id_karyawan"] == 2)
    assert staff["status_tersedia"] and Decimal(staff["akumulasi_nilai"]) == 800000
    history = get("/management/employees/2")
    assert history[0]["feedback"] == "Warna sesuai" and history[0]["rating_customer"] == 5
    assert history[0]["metode_pembayaran"] == "QRIS"
    customer_id = history[0]["id_customer"]
    assert get(f"/management/customers/{customer_id}")[0] == history[0]
    after = get("/dashboard")
    assert Decimal(after["pendapatan"]) - Decimal(before["pendapatan"]) == 350000
    assert after["transaksi"] == before["transaksi"] + 1
    assert next(k for k in after["karyawan"] if k["id_karyawan"] == 2)["rating"] == 5
    assert post("/live/preview",body)["karyawan"]["id_karyawan"] == 3
    second = post("/live",dict(body,nama_lengkap="Kedua",id_karyawan=3),201)
    post(f"/live/{second['id_transaksi']}/pay",{"metode":"Tunai"})
    post(f"/live/{second['id_transaksi']}/close",{"reviews":[{"id_penugasan":second["id_penugasan"]}]})
    post("/live/preview",dict(body,no_hp="invalid"),422)
    post("/live",dict(body,harga_disepakati=1,id_karyawan=3),422)
    assert Decimal(str(get("/dashboard",params={"start":"2090-01-01","end":"2090-01-01"})["pendapatan"])) == 0
    return headers


def test_complete_live_flow(live_client):
    exercise_live(live_client)


def test_permissions_manager_and_no_candidate(live_client):
    client = live_client
    owner = owner_headers(client)
    for name,person in (("manager",1),("siska",2)):
        response = client.post("/accounts/employees",headers=owner,json={"username":name,"password":"TestPassword123!","id_karyawan":person})
        assert response.status_code == 201,response.text
    def login(name):
        r = client.post("/auth/login",json={"username":name,"password":"TestPassword123!"})
        return {"Authorization":"Bearer " + r.json()["access_token"]}
    employee,manager = login("siska"),login("manager")
    for path in ("/live","/dashboard","/management/customers"):
        assert client.get(path,headers=employee).status_code == 403
    assert client.get("/live",headers=manager).status_code == 200
    for path in ("/dashboard","/management/customers","/accounts/employees","/karyawan","/penugasan"):
        assert client.get(path,headers=manager).status_code == 403
    for k in client.auth_repo.karyawan.values():
        k["status_tersedia"] = False
    body = {"nama_lengkap":"Tidak dapat slot","no_hp":"081234567890","id_layanan":1}
    assert client.post("/live/preview",headers=manager,json=body).json()["karyawan"] is None
    assert client.post("/live",headers=manager,json=dict(body,unhandled=True,alasan="Tidak tersedia slot")).status_code == 201
    assert SalonService(client.auth_repo).dashboard()["unhandled"] == 1


def exercise_customer_identity(client):
    headers = owner_headers(client)
    body = {"nama_lengkap":"Nia Email","no_hp":"081234567899","email":"Nia@Example.com","id_layanan":1,"unhandled":True,"alasan":"Tidak tersedia slot"}
    def visit(data):
        response = client.post("/live",headers=headers,json=data)
        assert response.status_code == 201,response.text
        return response.json()["id_customer"]
    first = visit(body)
    assert visit(dict(body,nama_lengkap=" nia email ",no_hp="+62 812-3456-7899",email=" nia@example.COM ")) == first
    # Matching just the phone must not merge two different customer identities.
    assert visit(dict(body,nama_lengkap="Orang lain")) != first
    assert visit(dict(body,email="lain@example.com")) != first
    assert visit(dict(body,no_hp="081234567888")) != first
    blank = {"nama_lengkap":"Tanpa kontak","id_layanan":1,"unhandled":True,"alasan":"Tidak tersedia slot"}
    no_contact = visit(blank)
    assert visit(dict(blank,email=" ",no_hp=" ")) == no_contact
    response = client.post("/live/preview",headers=headers,json={"nama_lengkap":"Email salah","id_layanan":1,"email":"bukan-email"})
    assert response.status_code == 422
    rows = client.get("/management/customers",headers=headers,params={"q":"nia email"}).json()
    assert len(rows) == 3
    stored = next(r for r in rows if r["id_customer"] == first)
    assert stored["email"] == "nia@example.com" and stored["no_hp"] == "+6281234567899"
    for _ in range(2):
        registration = {k:v for k,v in body.items() if k not in ("unhandled","alasan")}
        preview = client.post("/live/preview",headers=headers,json=registration).json()
        response = client.post("/live",headers=headers,json=dict(registration,id_karyawan=preview["karyawan"]["id_karyawan"]))
        assert response.status_code == 201,response.text
        job = response.json()
        assert client.post(f"/live/{job['id_transaksi']}/pay",headers=headers,json={"metode":"Tunai"}).status_code == 200
        assert client.post(f"/live/{job['id_transaksi']}/close",headers=headers,
            json={"reviews":[{"id_penugasan":job["id_penugasan"]}]}).status_code == 200
    history = client.get(f"/management/customers/{first}",headers=headers).json()
    assert len(history) == 4 and {j["id_customer"] for j in history} == {first}
    assert sum(j["status_tugas"] == "Tidak terlayani" for j in history) == 2
    assert len(client.get("/management/customers",headers=headers,params={"q":"nia email"}).json()) == 3
    return first


def test_customer_identity_reuses_id_and_validates_email(live_client):
    exercise_customer_identity(live_client)
