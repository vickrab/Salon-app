from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from salon_pos.api import create_app
from salon_pos.errors import Conflict, Invalid
from salon_pos.memory_repo import MemoryRepository
from salon_pos.service import SalonService

SK = {1: "Senior"}


def make():
    r = MemoryRepository()
    r.add_layanan(1, "Potong", 1, 100000)
    r.add_karyawan(1, "Sari", akumulasi=500000, skills=SK)
    r.add_karyawan(2, "Dewi", akumulasi=200000, skills=SK)
    r.add_karyawan(3, "Budi", akumulasi=0, skills={2: "Junior"})   # skill beda
    r.add_karyawan(4, "Kasir", role="Kasir", akumulasi=0, skills=SK)  # role salah
    r.add_karyawan(9, "Owner", role="Manager")
    r.find_or_create_customer("A", "081")
    return r, SalonService(r)


def test_pilih_akumulasi_terkecil_dan_filter_skill_role():
    _, s = make()
    out = s.rekomendasi(1)
    assert out["rekomendasi"]["id_karyawan"] == 2
    assert [a["id_karyawan"] for a in out["alternatif"]] == [1]


def test_tie_break_giliran_terlama():
    r, s = make()
    r.karyawan[1]["akumulasi_nilai"] = r.karyawan[2]["akumulasi_nilai"] = 100
    r.karyawan[1]["last_assigned_at"] = datetime(2026, 1, 1)
    r.karyawan[2]["last_assigned_at"] = datetime(2026, 1, 2)
    assert s.rekomendasi(1)["rekomendasi"]["id_karyawan"] == 1


def test_no_candidate():
    r, s = make()
    r.karyawan[1]["status_tersedia"] = r.karyawan[2]["status_tersedia"] = False
    assert s.rekomendasi(1)["status"] == "NO_CANDIDATE"


def test_assign_otomatis_membuat_sibuk_lalu_orang_berikutnya():
    r, s = make()
    c = r.find_or_create_customer("A", "081")
    p1 = s.assign(c["id_customer"], 9, 1, 100000)
    p2 = s.assign(c["id_customer"], 9, 1, 100000)
    assert (p1["id_karyawan"], p2["id_karyawan"]) == (2, 1)
    with pytest.raises(Conflict):
        s.assign(c["id_customer"], 9, 1, 100000)


def test_override_karyawan_sibuk_ditolak():
    r, s = make()
    s.assign(1, 9, 1, 100000, id_karyawan=2)
    with pytest.raises(Invalid):
        s.assign(1, 9, 1, 100000, id_karyawan=2)
    with pytest.raises(Invalid):
        s.assign(1, 9, 1, 100000, id_karyawan=3)  # tidak punya skill


def test_selesai_akumulasi_komisi_rating():
    r, s = make()
    p = s.assign(1, 9, 1, 100000, id_karyawan=2)
    s.selesai(p["id_penugasan"], 5)
    k = r.karyawan[2]
    assert k["akumulasi_nilai"] == 300000 and k["status_tersedia"]
    assert r.tugas[p["id_penugasan"]]["komisi_tercatat"] == 30000
    p2 = s.assign(1, 9, 1, 100000, id_karyawan=2)
    s.selesai(p2["id_penugasan"], 3)
    assert k["rating_rata_rata"] == 4.0


def test_batal_tidak_masuk_akumulasi_dan_tidak_bisa_diulang():
    r, s = make()
    p = s.assign(1, 9, 1, 100000, id_karyawan=2)
    s.batal(p["id_penugasan"])
    assert r.karyawan[2]["akumulasi_nilai"] == 200000 and r.karyawan[2]["status_tersedia"]
    with pytest.raises(Conflict):
        s.selesai(p["id_penugasan"])


def test_bayar_dan_laporan():
    r, s = make()
    p = s.assign(1, 9, 1, 150000, id_karyawan=2)
    with pytest.raises(Conflict):
        s.bayar(p["id_transaksi"], "QRIS")       # masih Proses
    s.selesai(p["id_penugasan"], 4)
    s.bayar(p["id_transaksi"], "QRIS")
    today = date.today()
    keu = s.laporan("keuangan", today, today)
    assert keu["total_pendapatan"] == 150000 and keu["total_komisi"] == 45000
    assert s.laporan("layanan", today, today)[0]["jumlah"] == 1
    with pytest.raises(Invalid):
        s.laporan("keuangan", today, today - timedelta(days=1))


def test_api_flow_dan_api_key(monkeypatch):
    r, s = make()
    c = TestClient(create_app(s))
    assert c.get("/layanan/1/rekomendasi").json()["rekomendasi"]["id_karyawan"] == 2
    body = dict(id_customer=1, id_manager=9, id_layanan=1, harga_disepakati=120000)
    pid = c.post("/penugasan", json=body)
    assert pid.status_code == 201
    pid = pid.json()
    assert c.post(f"/penugasan/{pid['id_penugasan']}/selesai", json={"rating_customer": 5}).status_code == 200
    assert c.post(f"/penugasan/{pid['id_penugasan']}/selesai").status_code == 409
    assert c.post("/penugasan", json={**body, "harga_disepakati": 0}).status_code == 422
    assert c.get("/layanan/99/rekomendasi").status_code == 404
    monkeypatch.setenv("MANAGER_API_KEY", "rahasia")
    assert c.post("/penugasan", json=body).status_code == 401
    assert c.post("/penugasan", json=body, headers={"X-API-Key": "rahasia"}).status_code == 201
