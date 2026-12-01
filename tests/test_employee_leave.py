from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest

from app import SalonApp
from salon_pos.errors import Conflict, Invalid
from salon_pos.service import SALON_TZ
from test_booking_gui import LocalApi, settle
from test_live import live_client, owner_headers
from test_booking_postgres import pg_repo


def staff_headers(client, owner, employee_id):
    name = f"staff{employee_id}"
    assert client.post("/accounts/employees",headers=owner,json={
        "username":name,"password":"EmployeeTest123!","id_karyawan":employee_id}).status_code == 201
    token = client.post("/auth/login",json={"username":name,"password":"EmployeeTest123!"}).json()["access_token"]
    return {"Authorization":"Bearer "+token}


def test_leave_api_and_gui(live_client,tk_gc,monkeypatch):
    client = live_client
    owner = owner_headers(client)
    headers = [staff_headers(client,owner,i) for i in (2,3,4)]
    today = datetime.now(SALON_TZ).date()
    day = (today+timedelta(days=7)).isoformat()
    assert client.post("/employee/leave",json={"tanggal":day}).status_code == 401
    assert client.post("/employee/leave",headers=owner,json={"tanggal":day}).status_code == 403
    assert client.post("/employee/leave",headers=headers[0],json={"tanggal":day,"id_karyawan":3}).status_code == 422
    for invalid in (today-timedelta(days=1),today,today+timedelta(days=6)):
        assert client.post("/employee/leave",headers=headers[0],json={"tanggal":invalid.isoformat()}).status_code == 422
    assert client.post("/employee/leave",headers=headers[0],json={"tanggal":"invalid"}).status_code == 422
    assert client.post("/employee/leave",headers=headers[0],json={"tanggal":day}).status_code == 201
    assert client.post("/employee/leave",headers=headers[0],json={"tanggal":day}).status_code == 409
    assert client.get("/employee/leave",headers=headers[1],params={"id_karyawan":2}).json()["libur"] == []
    assert client.post("/employee/leave",headers=headers[1],json={"tanggal":day}).status_code == 201
    warnings = []
    monkeypatch.setattr("employee_views.messagebox.showwarning",lambda title,message,**kw:warnings.append(message))
    app = SalonApp(employee=True,api=LocalApi(client,headers[2]))
    try:
        settle(app,app.pages["Income"])
        app.show_page("Shift")
        page = app.pages["Shift"]
        settle(app,page)
        page.day.delete(0,"end")
        page.day.insert(0,day)
        page.submit()
        settle(app,page)
        assert "Dua karyawan" in warnings[-1] and "ganti hari" in warnings[-1]
        assert not page.table.tree.get_children()
        page.day.delete(0,"end")
        page.day.insert(0,(today+timedelta(days=8)).isoformat())
        page.submit()
        settle(app,page)
        assert len(page.table.tree.get_children()) == 1
        assert "berhasil dicatat" in page.notice.cget("text")
        app.geometry("1000x700")
        app.update()
        assert page.table.tree.winfo_height() > 90
    finally:
        app.destroy()


def check_concurrent_requests(repo,ids):
    day = datetime.now(SALON_TZ).date()+timedelta(days=7)
    with pytest.raises(Invalid):
        repo.request_leave(ids[0],day-timedelta(days=1))
    def submit(i):
        try:
            return repo.request_leave(i,day)
        except Conflict:
            return None
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(submit,ids*2))
    assert sum(r is not None for r in results) == 2
    assert sum(len(repo.list_leave(i)) for i in ids) == 2
    assert repo.request_leave(ids[0],day+timedelta(days=1))["tanggal"] == day+timedelta(days=1)


def test_memory_leave_concurrency(live_client):
    check_concurrent_requests(live_client.auth_repo,[2,3,4])


def test_postgres_leave_concurrency_and_assignment(pg_repo):
    repo = pg_repo
    repo._one("INSERT INTO karyawan (id_karyawan,nama,kontak,role) VALUES (3,'Ketiga','0833','Stylist') RETURNING *")
    check_concurrent_requests(repo,[1,2,3])
    # Simulate reaching the booked date without changing the machine clock.
    repo._one("INSERT INTO karyawan_libur (id_karyawan,tanggal) VALUES (1,CURRENT_DATE) RETURNING *")
    assert 1 not in {r["id_karyawan"] for r in repo.get_candidates(1)}
    customer = repo.find_or_create_customer("Leave test",None)
    with pytest.raises(Conflict,match="libur"):
        repo.create_penugasan(customer["id_customer"],9,1,1,75000)


def test_memory_leave_excludes_assignment(live_client):
    repo = live_client.auth_repo
    repo.libur.append(dict(id_karyawan=2,tanggal=datetime.now(SALON_TZ).date()))
    assert 2 not in {r["id_karyawan"] for r in repo.get_candidates(1)}
    with pytest.raises(Conflict):
        repo.live_register("Libur",None,1,2)
    customer = repo.find_or_create_customer("Leave test",None)
    with pytest.raises(Conflict,match="libur"):
        repo.create_penugasan(customer["id_customer"],1,1,2,75000)
