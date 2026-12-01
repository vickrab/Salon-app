from datetime import datetime, timedelta
from decimal import Decimal
import time

from app import SalonApp
from employee_views import job_time, stars, feedback_preview
from salon_pos.service import SALON_TZ
from test_booking_gui import LocalApi, settle
from test_live import live_client, owner_headers
from views import rupiah


def wait_until(app,condition):
    deadline = time.monotonic()+7
    while time.monotonic() < deadline:
        app.update()
        if condition():
            return
        time.sleep(.02)
    assert condition(), "Automatic refresh did not show the latest employee data"


def exercise_employee_gui(client):
    owner = owner_headers(client)
    for name,employee_id in (("siska",2),("rina",3)):
        result = client.post("/accounts/employees",headers=owner,json={"username":name,"password":"EmployeeTest123!","id_karyawan":employee_id})
        assert result.status_code == 201,result.text
    def login(name):
        result = client.post("/auth/login",json={"username":name,"password":"EmployeeTest123!"}).json()
        return {"Authorization":"Bearer " + result["access_token"]}
    staff = login("siska")
    other = login("rina")
    other_before = client.get("/employee/me",headers=other).json()
    app = SalonApp(employee=True,api=LocalApi(client,staff))
    errors = []
    app.report_callback_exception = lambda *args: errors.append(str(args[1]))
    try:
        assert set(app.navigation) == {"Income","Feedback","Shift"}
        income = app.pages["Income"]
        settle(app,income)
        assert income.balance.cget("text") == rupiah(0) and not income.entries
        employee = client.get("/employee/me",headers=staff).json()["karyawan"]
        app.show_page("Feedback")
        feedback = app.pages["Feedback"]
        settle(app,feedback)
        assert "Belum ada rating" in feedback.score.cget("text")
        app.show_page("Income")
        settle(app,income)
        # Owner's checkout updates an already open employee screen without a manual reload.
        registration = {"nama_lengkap":"Customer Income","id_layanan":1,"id_karyawan":2}
        response = client.post("/live",headers=owner,json=registration)
        assert response.status_code == 201,response.text
        job = response.json()
        wait_until(app,lambda:len(income.entries)==1)
        assert income.entries[0]["status_tugas"] == "Proses"
        assert income.balance.cget("text") == rupiah(0)
        assert client.post(f"/live/{job['id_transaksi']}/pay",headers=owner,json={"metode":"Debit"}).status_code == 200
        long_feedback = "Sangat rapi dan nyaman. "*40
        response = client.post(f"/live/{job['id_transaksi']}/close",headers=owner,json={"reviews":[
            {"id_penugasan":job["id_penugasan"],"rating":4,"feedback":long_feedback}]})
        assert response.status_code == 200,response.text
        commission = (Decimal(str(job["harga_disepakati"]))*Decimal(str(employee["persentase_komisi"]))/100).quantize(Decimal(".01"))
        wait_until(app,lambda:income.balance.cget("text")==rupiah(commission))
        assert "1 layanan selesai" in income.metrics.cget("text")
        assert "Otomatis setiap 5 detik" in income.updated.cget("text")
        income.period.current(1)
        income.period.event_generate("<<ComboboxSelected>>")
        settle(app,income)
        assert len(income.entries) == 1
        app.show_page("Feedback")
        settle(app,feedback)
        assert feedback.stars.cget("text") == stars(4)
        assert "4.00 / 5 dari 1 penilaian" in feedback.score.cget("text")
        row = feedback.table.tree.get_children()[0]
        values = feedback.table.tree.item(row,"values")
        assert values[1] == feedback_preview(long_feedback) and values[3] == rupiah(job["harga_disepakati"])
        feedback.table.tree.selection_set(row)
        settle(app,feedback)
        assert feedback.detail.get("1.0","end-1c") == feedback_preview(long_feedback)
        assert not feedback.expand_button.instate(["disabled"])
        dialog = feedback.expand()
        app.update()
        import tkinter as tk
        body = dialog.winfo_children()[0]
        content = next(w for w in body.winfo_children() if isinstance(w,tk.Text))
        assert content.get("1.0","end-1c") == long_feedback.strip()
        assert content.cget("state") == "disabled"
        dialog.destroy()
        app.geometry("1000x700")
        app.update()
        assert feedback.table.tree.winfo_height() > 90
        assert feedback.detail.winfo_rooty()+feedback.detail.winfo_height() < app.winfo_rooty()+app.winfo_height()
        assert client.get("/employee/me",headers=other).json() == other_before
        assert client.get("/employee/me",headers=staff,params={"id_karyawan":3}).json()["karyawan"]["id_karyawan"] == 2
        assert not errors,errors
    finally:
        app.destroy()


def test_employee_income_and_feedback_update_from_owner_checkout(live_client,tk_gc):
    exercise_employee_gui(live_client)


def test_income_date_order_filter_and_unrated_feedback(live_client,tk_gc):
    repo = live_client.auth_repo
    owner = owner_headers(live_client)
    live_client.post("/accounts/employees",headers=owner,json={"username":"siska","password":"EmployeeTest123!","id_karyawan":2})
    token = live_client.post("/auth/login",json={"username":"siska","password":"EmployeeTest123!"}).json()["access_token"]
    for days,rating,feedback_text in ((8,5,"Bagus"),(0,None,"Feedback tanpa rating"),(2,3,None)):
        customer = repo.find_or_create_customer(f"Hari {days}",None)
        job = repo.create_penugasan(customer["id_customer"],1,1,2,Decimal("100000"))
        repo.selesai(job["id_penugasan"],rating)
        job["waktu_selesai"] = datetime.now(SALON_TZ).replace(tzinfo=None)-timedelta(days=days)
        job["feedback"] = feedback_text
    app = SalonApp(employee=True,api=LocalApi(live_client,{"Authorization":"Bearer "+token}))
    try:
        income = app.pages["Income"]
        settle(app,income)
        assert [r["nama_lengkap"] for r in income.entries] == ["Hari 0","Hari 2","Hari 8"]
        total = income.balance.cget("text")
        assert total == rupiah(90000)
        assert "Belum lunas: " + rupiah(90000) in income.breakdown.cget("text")
        income.period.current(2)
        income.render()
        assert len(income.entries) == 2 and income.balance.cget("text") == total
        income.period.current(1)
        income.render()
        assert len(income.entries) == 1
        app.show_page("Feedback")
        page = app.pages["Feedback"]
        settle(app,page)
        assert "4.00 / 5 dari 2 penilaian" in page.score.cget("text")
        first = page.table.tree.item(page.table.tree.get_children()[0],"values")
        assert first[1] == "Feedback tanpa rating" and first[4] == "Belum dinilai"
        page.table.tree.selection_set(page.table.tree.get_children()[0])
        settle(app,page)
        assert page.expand_button.instate(["disabled"])
        # A feedback update on the open tab is picked up by the existing app timer.
        repo.tugas[2]["feedback"] = "Feedback diperbarui"
        wait_until(app,lambda:page.rows[2]["feedback"] == "Feedback diperbarui")
    finally:
        app.destroy()
