from datetime import datetime
from decimal import Decimal

import pytest

from app import SalonApp
from history_views import HistoryEditDialog, ReasonDialog
from test_backup_postgres import backup_client
from test_booking_gui import LocalApi, settle
from test_live import live_client, owner_headers


@pytest.mark.parametrize("fixture",["live_client","backup_client"])
def test_reasons_history_cancel_and_audited_money_correction(fixture,request):
    client = request.getfixturevalue(fixture)
    owner = owner_headers(client)
    def post(path,body,code=200):
        r = client.post(path,json=body,headers=owner)
        assert r.status_code == code,r.text
        return r.json()
    body = dict(nama_lengkap="Riwayat test",no_hp="081234567899",email="history@example.com",id_layanan=1)
    post("/live",dict(body,unhandled=True),422)
    failed = post("/live",dict(body,unhandled=True,alasan="Semua karyawan sibuk"),201)
    customer = failed["id_customer"]
    history = client.get(f"/management/customers/{customer}",headers=owner).json()
    assert len(history) == 1 and history[0]["status_tugas"] == "Tidak terlayani"
    dashboard = client.get("/dashboard",headers=owner).json()
    row = next(r for r in dashboard["kunjungan_gagal"] if r["id_reservasi"] == failed["id_reservasi"])
    assert row["email"] == body["email"] and row["no_hp"] == "+6281234567899"
    assert row["alasan_tidak_terlayani"] == "Semua karyawan sibuk" and row["waktu_kejadian"]
    empty = client.get("/dashboard",headers=owner,params={"start":"2000-01-01","end":"2000-01-01"}).json()
    assert empty["kunjungan_gagal"] == []
    canceled = post("/live",dict(body,canceled=True,alasan="Customer ganti rencana"),201)
    assert not canceled["unhandled"]
    catalog = client.get("/catalog",headers=owner).json()
    assert catalog["layanan"] == client.get("/layanan").json()
    chosen = post("/live/preview",body)["karyawan"]["id_karyawan"]
    job = post("/live",dict(body,id_karyawan=chosen),201)
    post(f"/live/{job['id_transaksi']}/cancel",{"alasan":"Customer harus pergi"})
    assert all(r["id_transaksi"] != job["id_transaksi"] for r in client.get("/live",headers=owner).json())
    chosen = post("/live/preview",body)["karyawan"]["id_karyawan"]
    job = post("/live",dict(body,id_karyawan=chosen),201)
    post(f"/live/{job['id_transaksi']}/pay",{"metode":"Debit"})
    post(f"/live/{job['id_transaksi']}/cancel",{"alasan":"Tidak boleh batal setelah lunas"},409)
    post(f"/live/{job['id_transaksi']}/close",{"reviews":[{"id_penugasan":job["id_penugasan"],"rating":5}]})
    staff_before = next(k for k in client.auth_repo.list_karyawan() if k["id_karyawan"] == chosen)
    finished = next(j for j in client.auth_repo.list_penugasan() if j["id_penugasan"] == job["id_penugasan"])
    edit = dict(version=0,alasan="Koreksi nilai layanan sesuai nota",harga_disepakati="180000.50",komisi_tercatat="50000.25",
        waktu_selesai="2026-01-02T10:20:30+07:00",rating_customer=3,feedback="Feedback dikoreksi")
    url = f"/history/layanan/{job['id_penugasan']}"
    r = client.put(url,headers=owner,json=edit)
    assert r.status_code == 200,r.text
    assert r.json()["edit_version"] == 1 and r.json()["edited_at"]
    assert client.put(url,headers=owner,json=edit).status_code == 409
    after = next(j for j in client.auth_repo.list_penugasan() if j["id_penugasan"] == job["id_penugasan"])
    assert after["harga_disepakati"] == Decimal("180000.50")
    assert after["komisi_tercatat"] == Decimal("50000.25") and after["total_tagihan"] == Decimal("180000.50")
    staff_after = next(k for k in client.auth_repo.list_karyawan() if k["id_karyawan"] == chosen)
    assert staff_after["akumulasi_nilai"] == staff_before["akumulasi_nilai"] + Decimal("180000.50")-finished["harga_disepakati"]
    audit = client.get(url+"/edits",headers=owner).json()
    assert len(audit) == 1 and audit[0]["username"] == "owner" and audit[0]["alasan"] == edit["alasan"]
    assert Decimal(str(audit[0]["sesudah"]["komisi_tercatat"])) == Decimal("50000.25")
    report = client.get(f"/management/employees/{chosen}/income",headers=owner,params={"month":"2026-01"}).json()
    assert any(j["id_penugasan"] == job["id_penugasan"] for j in report["pekerjaan"])
    invalid = dict(edit,version=1,komisi_tercatat="900000")
    assert client.put(url,headers=owner,json=invalid).status_code == 422
    assert len(client.get(url+"/edits",headers=owner).json()) == 1
    visit_url = f"/history/kunjungan/{failed['id_reservasi']}"
    change = dict(version=0,alasan="Koreksi kategori",unhandled=False,alasan_tidak_terlayani="Tamu membatalkan sendiri")
    assert client.put(visit_url,headers=owner,json=change).status_code == 200
    assert client.get(visit_url+"/edits",headers=owner).json()[0]["sebelum"]["unhandled"] is True
    assert client.put(url,json=edit).status_code == 401
    from salon_pos.auth import AuthService
    AuthService(client.auth_repo).create_account("history_staff","HistoryTest123!","employee",2)
    token = client.post("/auth/login",json={"username":"history_staff","password":"HistoryTest123!"}).json()["access_token"]
    assert client.put(url,headers={"Authorization":"Bearer "+token},json=edit).status_code == 403


def test_catalog_refresh_reason_popup_dashboard_and_edit_gui(live_client,tk_gc):
    api = LocalApi(live_client,owner_headers(live_client))
    app = SalonApp(api=api)
    try:
        page = app.pages["Live"]
        settle(app,page)
        live_client.auth_repo.add_layanan(2,"Layanan baru",1,123456)
        page.refresh()
        settle(app,page)
        assert len(page.services) == 2 and "123.456" in page.service["values"][1]
        assert "demo" in page.source.cget("text")
        page.name.insert(0,"Popup test")
        page.email.insert(0,"popup@example.com")
        page.confirm_button.invoke()
        settle(app,page)
        page.unhandle_button.invoke()
        popup = next(w for w in page.winfo_children() if isinstance(w,ReasonDialog))
        popup.save_button.invoke()
        assert popup.winfo_exists() and "wajib" in popup.error.cget("text")
        popup.reason.insert("1.0","Staf sedang penuh")
        popup.save_button.invoke()
        settle(app,page)
        app.show_page("Dashboard")
        dashboard = app.pages["Dashboard"]
        settle(app,dashboard)
        item = dashboard.failed_table.tree.get_children()[0]
        dashboard.failed_table.tree.selection_set(item)
        app.update()
        assert "popup@example.com" in dashboard.failure_detail.get("1.0","end")
        assert "Staf sedang penuh" in dashboard.failure_detail.get("1.0","end")
        app.show_page("Management")
        management = app.pages["Management"]
        settle(app,management)
        history = management.customers
        history.people.tree.selection_set(history.people.tree.get_children()[0])
        settle(app,history)
        history.history.tree.selection_set(history.history.tree.get_children()[0])
        app.update()
        history.edit_button.invoke()
        dialog = next(w for w in history.winfo_children() if isinstance(w,HistoryEditDialog))
        settle(app,dialog.page)
        dialog.reason.insert("1.0","Status seharusnya batal")
        dialog.status.set("Batal")
        dialog.save_button.invoke()
        settle(app,history)
        values = history.history.tree.item(history.history.tree.get_children()[0],"values")
        assert "Batal" in values and "Diedit 1 kali" in values
        body = dict(nama_lengkap="Popup test",email="popup@example.com",id_layanan=1)
        staff = api.request("POST","/live/preview",json=body)["karyawan"]["id_karyawan"]
        job = api.request("POST","/live",json=dict(body,id_karyawan=staff))
        api.request("POST",f"/live/{job['id_transaksi']}/pay",json={"metode":"Tunai"})
        api.request("POST",f"/live/{job['id_transaksi']}/close",json={"reviews":[{"id_penugasan":job["id_penugasan"]}]})
        history.select()
        settle(app,history)
        selected = next(i for i in history.history.tree.get_children()
                        if history.history.tree.item(i,"values")[0] == str(job["id_penugasan"]))
        history.history.tree.selection_set(selected)
        app.update()
        history.edit_button.invoke()
        dialog = next(w for w in history.winfo_children() if isinstance(w,HistoryEditDialog))
        settle(app,dialog.page)
        for key,value in (("harga_disepakati","250000"),("komisi_tercatat","75000"),("rating_customer","4")):
            dialog.fields[key].delete(0,"end")
            dialog.fields[key].insert(0,value)
        dialog.reason.insert("1.0","Koreksi nominal sesuai nota customer")
        dialog.save_button.invoke()
        settle(app,history)
        changed = next(j for j in live_client.auth_repo.list_penugasan() if j["id_penugasan"] == job["id_penugasan"])
        assert changed["harga_disepakati"] == 250000 and changed["komisi_tercatat"] == 75000
        assert changed["rating_customer"] == 4 and changed["edit_version"] == 1
    finally:
        app.destroy()
