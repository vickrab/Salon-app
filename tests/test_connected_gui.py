from fastapi.testclient import TestClient

from history_views import ReasonDialog
from app import SalonApp
from salon_pos.demo import create_demo_app
from test_booking_gui import LocalApi, settle


def exercise_live_gui(client, headers):
    app = SalonApp(api=LocalApi(client,headers))
    errors = []
    app.report_callback_exception = lambda *args: errors.append(str(args[1]))
    try:
        live = app.pages["Live"]
        settle(app,live)
        assert set(app.navigation) == {"Live","Dashboard","Management"}
        assert len(live.tabs.tabs()) == 2
        live.name.insert(0,"Nia GUI")
        live.email.insert(0,"nia.gui@example.com")
        live.confirm_button.invoke()
        settle(app,live)
        assert live.preview and live.confirm_button.cget("text") == "Mulai layanan"
        assert live.phone.instate(["disabled"]) and live.email.instate(["disabled"])
        live.cancel_button.invoke()
        assert live.confirm_button.cget("text") == "Cari staf"
        assert not live.phone.instate(["disabled"])
        assert client.get("/live",headers=headers).json() == []
        live.confirm_button.invoke()
        settle(app,live)
        live.confirm_button.invoke()
        settle(app,live)
        assert len(live.ongoing_rows) == 1
        assert live.email.get() == ""
        row = live.ongoing_rows[0]
        live.open_payment(row)
        dialog = live.payment_dialog
        assert dialog.winfo_exists()
        dialog.method.set("Debit")
        dialog.pay_button.invoke()
        settle(app,dialog.page)
        assert dialog.reviews and dialog.submit_button.winfo_ismapped()
        # Closing after payment must leave a resumable feedback step.
        dialog.close()
        settle(app,live)
        assert live.ongoing_rows[0]["status_pembayaran"] == "Lunas"
        live.open_payment(live.ongoing_rows[0])
        dialog = live.payment_dialog
        _,rating,feedback = dialog.reviews[0]
        rating.set("4")
        feedback.insert("1.0","Rapi dan nyaman")
        dialog.submit_button.invoke()
        settle(app,live)
        assert live.ongoing_rows == []
        live.tabs.select(0)
        live.name.insert(0,"Unhandle GUI")
        live.confirm_button.invoke()
        settle(app,live)
        live.unhandle_button.invoke()
        reason = next(w for w in live.winfo_children() if isinstance(w,ReasonDialog))
        reason.reason.insert("1.0","Tidak tersedia waktu")
        reason.save_button.invoke()
        settle(app,live)
        assert "tercatat" in live.message.cget("text")
        app.show_page("Dashboard")
        dashboard = app.pages["Dashboard"]
        settle(app,dashboard)
        assert len(dashboard.tiles) == 6
        assert dashboard.data["unhandled"] == 1
        app.geometry("1000x700")
        app.update()
        panel_bottom = dashboard.grid_panel.winfo_rooty() + dashboard.grid_panel.winfo_height()
        for panel in dashboard.grid_panel.winfo_children():
            assert panel.winfo_ismapped() and panel.winfo_height() > 70
            assert panel.winfo_rooty() + panel.winfo_height() <= panel_bottom
        app.geometry("1140x780")
        app.update()
        for tile in dashboard.tiles:
            dashboard.enlarge(tile)
            app.update()
        from tkinter import Toplevel
        windows = [w for w in dashboard.winfo_children() if isinstance(w,Toplevel)]
        assert len(windows) == 6
        for window in windows:
            window.destroy()
        app.show_page("Management")
        management = app.pages["Management"]
        settle(app,management)
        page = management.customers
        page.search.insert(0,"Nia GUI")
        page.refresh()
        settle(app,page)
        items = page.people.tree.get_children()
        assert len(items) == 1
        assert "nia.gui@example.com" in page.people.tree.item(items[0],"values")
        page.people.tree.selection_set(items[0])
        settle(app,page)
        history = page.history.tree.get_children()
        assert len(history) == 1
        assert "Rapi dan nyaman" in page.history.tree.item(history[0],"values")
        management.tabs.select(1)
        settle(app,management)
        employees = management.employees
        employees.search.insert(0,row["layanan"][0]["nama_karyawan"])
        employees.refresh()
        settle(app,employees)
        people = employees.people.tree.get_children()
        assert len(people) == 1
        employees.people.tree.selection_set(people[0])
        settle(app,employees)
        rows = employees.history.tree.get_children()
        assert any("Rapi dan nyaman" in employees.history.tree.item(i,"values") for i in rows)
        employees.search.delete(0,"end")
        employees.search.insert(0,"Nama tidak ada 9988")
        employees.refresh()
        settle(app,employees)
        assert not employees.people.tree.get_children() and not employees.history.tree.get_children()
        assert not errors, errors
    finally:
        app.destroy()


def test_owner_live_payment_dashboard_management(tk_gc):
    with TestClient(create_demo_app()) as client:
        login = client.post("/auth/login",json={"username":"owner","password":"SalonDemo123!"}).json()
        exercise_live_gui(client,{"Authorization":"Bearer " + login["access_token"]})


def test_unhandle_when_every_qualified_employee_is_busy(tk_gc):
    with TestClient(create_demo_app()) as client:
        login = client.post("/auth/login",json={"username":"owner","password":"SalonDemo123!"}).json()
        headers = {"Authorization":"Bearer " + login["access_token"]}
        for index in range(2):
            body = {"nama_lengkap":f"Busy {index}","id_layanan":1}
            preview = client.post("/live/preview",headers=headers,json=body).json()
            response = client.post("/live",headers=headers,json=dict(body,id_karyawan=preview["karyawan"]["id_karyawan"]))
            assert response.status_code == 201
        app = SalonApp(api=LocalApi(client,headers))
        try:
            page = app.pages["Live"]
            settle(app,page)
            page.name.insert(0,"Tidak dapat layanan")
            page.confirm_button.invoke()
            settle(app,page)
            assert page.preview is None and page.confirm_button.instate(["disabled"])
            assert page.cancel_button.winfo_ismapped() and page.unhandle_button.winfo_ismapped()
            page.unhandle_button.invoke()
            reason = next(w for w in page.winfo_children() if isinstance(w,ReasonDialog))
            reason.reason.insert("1.0","Semua staf sibuk")
            reason.save_button.invoke()
            settle(app,page)
            assert client.get("/dashboard",headers=headers).json()["unhandled"] == 1
            assert len(client.get("/live",headers=headers).json()) == 2
        finally:
            app.destroy()
