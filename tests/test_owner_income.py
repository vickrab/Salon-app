"""Owner monthly payroll reference, through the API and real Tk callbacks."""
from datetime import datetime, timezone
from decimal import Decimal
from threading import Event

import pytest

from app import SalonApp
from salon_pos import service as service_module
from salon_pos.auth import AuthService
from salon_pos.service import SALON_TZ
from test_backup_postgres import backup_client
from test_booking_gui import LocalApi, settle
from test_live import live_client, owner_headers
from views import rupiah


@pytest.fixture
def frozen_month(monkeypatch):
    class MonthEnd(datetime):
        @classmethod
        def now(cls, tz=None):
            value = datetime(2028,3,31,23,59,59,tzinfo=SALON_TZ)
            return value.astimezone(tz) if tz else value.replace(tzinfo=None)
    monkeypatch.setattr(service_module,"datetime",MonthEnd)


def seed_income(repo):
    customer = repo.find_or_create_customer("Monthly test","081234567812")
    rate = next(k["persentase_komisi"] for k in repo.list_karyawan() if k["id_karyawan"] == 2) / 100
    jobs = []
    for employee,amount,when,paid in (
        (2,100000,"2027-12-31T23:59:59",True),
        (2,200000,"2028-02-29T23:59:59",True),
        (2,300000,"2028-03-01T00:00:00",True),
        (2,400000,"2028-03-31T23:59:59",False),
        (2,500000,"2028-04-01T00:00:00",True),
        (3,900000,"2028-03-15T12:00:00",True),
    ):
        job = repo.create_penugasan(customer["id_customer"],1,1,employee,Decimal(amount))
        repo.selesai(job["id_penugasan"])
        if paid:
            repo.bayar(job["id_transaksi"],"QRIS")
        stamp = datetime.fromisoformat(when)
        if hasattr(repo,"tugas"):
            repo.tugas[job["id_penugasan"]]["waktu_selesai"] = stamp
        else:
            with repo._cur() as cur:
                cur.execute("UPDATE detail_penugasan SET waktu_selesai=%s WHERE id_penugasan=%s",
                            (stamp,job["id_penugasan"]))
        jobs.append(job["id_penugasan"])
    canceled = repo.create_penugasan(customer["id_customer"],1,1,2,Decimal(800000))
    repo.batal(canceled["id_penugasan"])
    repo.create_penugasan(customer["id_customer"],1,1,2,Decimal(800000))
    # Historical commission must survive a later change to the employee's rate.
    if hasattr(repo,"karyawan"):
        repo.karyawan[2]["persentase_komisi"] = Decimal(99)
    else:
        with repo._cur() as cur:
            cur.execute("UPDATE karyawan SET persentase_komisi=99 WHERE id_karyawan=2")
    return rate,jobs


@pytest.mark.parametrize("source",["live_client","backup_client"])
def test_monthly_totals_boundaries_and_history(source,request,frozen_month):
    client = request.getfixturevalue(source)
    rate,jobs = seed_income(client.auth_repo)
    headers = owner_headers(client)
    def income(month=None,employee=2):
        response = client.get(f"/management/employees/{employee}/income",headers=headers,
                              params={} if month is None else {"month":month})
        assert response.status_code == 200,response.text
        return response.json()
    current = income()
    assert current["bulan"] == current["bulan_berjalan"] == "2028-03"
    assert current["ringkasan"]["jumlah_layanan"] == 2
    assert Decimal(current["ringkasan"]["nilai_layanan"]) == 700000
    assert Decimal(current["ringkasan"]["komisi"]) == 700000*rate
    assert Decimal(current["ringkasan"]["komisi_transaksi_lunas"]) == 300000*rate
    assert [j["id_penugasan"] for j in current["pekerjaan"]] == [jobs[3],jobs[2]]
    assert [r["bulan"] for r in current["riwayat_bulanan"]] == ["2028-04","2028-03","2028-02","2027-12"]
    assert Decimal(income("2028-02")["ringkasan"]["nilai_layanan"]) == 200000
    assert Decimal(income("2027-12")["ringkasan"]["nilai_layanan"]) == 100000
    empty = income("2028-01")
    assert empty["ringkasan"]["jumlah_layanan"] == 0 and empty["pekerjaan"] == []
    assert Decimal(empty["ringkasan"]["komisi"]) == 0
    assert Decimal(income(employee=3)["ringkasan"]["nilai_layanan"]) == 900000
    assert income(employee=1)["ringkasan"]["jumlah_layanan"] == 0


def test_monthly_timezone_validation_and_owner_only(live_client,frozen_month):
    client,repo = live_client,live_client.auth_repo
    rate,jobs = seed_income(repo)
    # Feb 29 at 17:00 UTC is exactly Mar 1 at 00:00 WIB.
    repo.tugas[jobs[2]]["waktu_selesai"] = datetime(2028,2,29,17,tzinfo=timezone.utc)
    headers = owner_headers(client)
    path = "/management/employees/2/income"
    result = client.get(path,headers=headers).json()
    assert Decimal(result["ringkasan"]["nilai_layanan"]) == 700000
    assert result["pekerjaan"][1]["waktu_selesai"] == "2028-03-01T00:00:00+07:00"
    for month in ("2028-00","2028-13","2028-1","0000-01","2028-03-01","", "abcd-ef"):
        assert client.get(path,headers=headers,params={"month":month}).status_code == 422
    assert client.get("/management/employees/99999/income",headers=headers).status_code == 404
    assert client.get(path).status_code == 401
    for username,role,staff in (("siska","employee",2),("manager","manager",1)):
        AuthService(repo).create_account(username,"MonthlyTest123!",role,staff)
        token = client.post("/auth/login",json={"username":username,"password":"MonthlyTest123!"}).json()["access_token"]
        assert client.get(path,headers={"Authorization":"Bearer "+token}).status_code == 403


def test_owner_selects_staff_and_historical_month_without_stale_results(live_client,frozen_month,tk_gc):
    rate,jobs = seed_income(live_client.auth_repo)
    api = LocalApi(live_client,owner_headers(live_client))
    app = SalonApp(api=api)
    errors = []
    app.report_callback_exception = lambda *args:errors.append(str(args[1]))
    release = Event()
    try:
        settle(app,app.visible_page)
        app.show_page("Management")
        management = app.pages["Management"]
        management.tabs.select(1)
        settle(app,management)
        page = management.employees
        def choose(staff):
            item = next(i for i in page.people.tree.get_children() if int(page.people.tree.item(i,"values")[0]) == staff)
            page.people.tree.selection_set(item)
            app.update()
        choose(2)
        settle(app,page)
        assert page.month.get() == "Bulan ini"
        assert page.income_value.cget("text") == rupiah(700000)
        assert page.income_commission.cget("text") == rupiah(700000*rate)
        assert len(page.history.tree.get_children()) == 2
        assert len(page.recap.tree.get_children()) == 4
        feb = next(i for i in page.recap.tree.get_children() if page.recap.tree.item(i,"values")[0] == "2028-02")
        page.recap.tree.selection_set(feb)
        app.update()
        assert page.month.get() == "Bulan ini"  # Refreshing rows must not change the filter.
        page.details.select(2)
        app.update()
        page.recap.tree.focus_force()
        page.recap.tree.event_generate("<Return>")
        settle(app,page)
        assert page.month.get() == "2028-02" and page.details.index(page.details.select()) == 0
        assert page.income_value.cget("text") == rupiah(200000)
        page.month.set("Bulan ini")
        page.month.event_generate("<<ComboboxSelected>>")
        settle(app,page)
        app.geometry("1000x700")
        app.update()
        summary = page.income_note.master.master.master
        for widget in (page.income_value,page.income_commission):
            assert widget.winfo_ismapped()
            assert widget.winfo_rooty()+widget.winfo_height() <= summary.canvas.winfo_rooty()+summary.canvas.winfo_height()
        summary.canvas.yview_moveto(1)
        app.update()
        assert page.income_note.winfo_rooty()+page.income_note.winfo_height() <= summary.canvas.winfo_rooty()+summary.canvas.winfo_height()
        original = api.request
        entered = Event()
        def delayed(method,path,**kwargs):
            if path == "/management/employees/2/income":
                entered.set()
                assert release.wait(5)
            return original(method,path,**kwargs)
        api.request = delayed
        page.select()
        assert entered.wait(2)
        choose(3)
        assert page.income_value.cget("text") == "-"
        assert not page.recap.tree.get_children()
        release.set()
        settle(app,page)
        assert "Rina" in page.heading.cget("text")
        assert page.income_value.cget("text") == rupiah(900000)
        page.search.insert(0,"no such employee")
        page.refresh()
        settle(app,page)
        assert page.income_value.cget("text") == "-"
        assert not page.history.tree.get_children() and not page.recap.tree.get_children()
        assert not errors,errors
    finally:
        release.set()
        app.destroy()
