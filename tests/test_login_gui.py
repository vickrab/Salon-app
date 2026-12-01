import tkinter as tk

from fastapi.testclient import TestClient
import pytest

from app import SalonApp
from salon_pos.client import SalonApi
from salon_pos.demo import create_demo_app
from test_booking_gui import LocalApi, settle


@pytest.mark.parametrize("username,page", [
    ("owner", "Live"), ("sari", "Income"), ("manager", "Live"),
])
def test_embedded_login_rejects_invalid_key_then_opens_own_workspace(monkeypatch, tk_gc, username, page):
    monkeypatch.delenv("MANAGER_API_KEY", raising=False)
    monkeypatch.delenv("EMPLOYEE_API_KEY", raising=False)
    with TestClient(create_demo_app()) as client:
        if username == "manager":
            login = client.post("/auth/login",json={"username":"owner","password":"SalonDemo123!"}).json()
            response = client.post("/accounts/employees",headers={"Authorization":"Bearer " + login["access_token"]},
                json={"username":"manager","password":"SalonDemo123!","id_karyawan":9})
            assert response.status_code == 201
        def request(api, method, path, **kwargs):
            return LocalApi(client, api.headers).request(method, path, **kwargs)
        monkeypatch.setattr(SalonApi, "request", request)
        app = SalonApp()
        try:
            login = app.login_page
            settle(app, login)
            assert login.winfo_ismapped()
            assert not app.pages and not app.navigation
            assert not any(isinstance(child, tk.Toplevel) for child in app.winfo_children())
            assert login.password.cget("show") == "*"
            login.submit_button.invoke()
            assert "wajib" in login.message.cget("text")
            login.username.insert(0, username)
            login.password.insert(0, "wrong-password")
            login.submit_button.invoke()
            settle(app, login)
            assert "salah" in login.message.cget("text")
            assert app.login_page is login and not app.pages
            login.password.delete(0, "end")
            login.password.insert(0, "SalonDemo123!")
            login.submit_button.invoke()
            settle(app, login)
            assert app.login_page is None
            assert app.visible_page is app.pages[page]
            if username == "sari":
                assert set(app.pages) == {"Income", "Feedback", "Shift"}
                assert "Sari" in app.pages[page].summary.cget("text")
            elif username == "owner":
                assert set(app.pages) == {"Live", "Dashboard", "Management"}
            if username == "manager":
                assert set(app.pages) == {"Live"}
            session_api = app.session_api
            token_headers = dict(session_api.headers)
            app.logout_button.invoke()
            settle(app, app.visible_page)
            assert app.login_page is not None and not app.pages and not app.navigation
            assert session_api.headers == {}
            assert client.get("/auth/me", headers=token_headers).status_code == 401
        finally:
            app.destroy()


def exercise_gui_setup(client, repo, monkeypatch):
    monkeypatch.setattr(SalonApi, "request", lambda api, method, path, **kwargs:
                        LocalApi(client, api.headers).request(method, path, **kwargs))
    app = SalonApp()
    try:
        login = app.login_page
        settle(app, login)
        assert login.creating_owner and login.confirm.winfo_ismapped()
        login.username.delete(0, "end")
        login.username.insert(0, "studio-owner")
        login.password.insert(0, "OwnerPassword123!")
        login.confirm.insert(0, "wrong")
        login.submit_button.invoke()
        assert "Konfirmasi" in login.message.cget("text")
        login.confirm.delete(0, "end")
        login.confirm.insert(0, "OwnerPassword123!")
        login.submit_button.invoke()
        settle(app, login)
        assert app.login_page is None
        assert repo.get_user("studio-owner")["role"] == "owner"
        from views import EmployeeAccountsPage
        app.show_page("Management")
        management = app.pages["Management"]
        management.tabs.select(1)
        settle(app, management)
        employees = management.employees
        assert employees.account_button.instate(["disabled"])
        row = next(i for i in employees.people.tree.get_children()
                   if int(employees.people.tree.item(i,"values")[0]) == 2)
        employees.people.tree.selection_set(row)
        settle(app,employees)
        employees.account_button.invoke()
        window = next(w for w in management.employees.winfo_children() if isinstance(w,tk.Toplevel))
        page = next(w for w in window.winfo_children() if isinstance(w,EmployeeAccountsPage))
        settle(app,page)
        assert page.employee_id == 2
        assert not any(isinstance(w,tk.ttk.Combobox) for w in page.winfo_children())
        page.username.insert(0, "siska")
        page.password.insert(0, "SiskaPassword123!")
        page.confirm.insert(0, "SiskaPassword123!")
        page.submit_button.invoke()
        settle(app, page)
        assert "tersimpan" in page.message.cget("text")
        assert repo.get_user("siska")["id_karyawan"] == 2
        window.destroy()
        app.show_page("Live")
        form = app.pages["Live"]
        settle(app, form)
        form.name.insert(0, "Customer Onsite")
        form.phone.insert(0, "081234567890")
        form.confirm_button.invoke()
        settle(app, form)
        assert form.confirm_button.cget("text") == "Mulai layanan"
        form.confirm_button.invoke()
        settle(app, form)
        assert any(r["nama_lengkap"] == "Customer Onsite" for r in form.ongoing_rows)
        users = repo.list_users()
        assert len(users) == 2 and {u["role"] for u in users} == {"owner", "employee"}
        app.logout_button.invoke()
        settle(app, app.visible_page)
        login = app.login_page
        assert not login.creating_owner
        login.username.insert(0, "siska")
        login.password.insert(0, "SiskaPassword123!")
        login.submit_button.invoke()
        settle(app, login)
        assert set(app.pages) == {"Income", "Feedback", "Shift"}
        assert "Siska" in app.visible_page.summary.cget("text")
    finally:
        app.destroy()


def test_owner_employee_setup_and_customer_without_account(monkeypatch, tk_gc):
    from salon_pos.api import create_app
    from salon_pos.memory_repo import MemoryRepository
    from salon_pos.service import SalonService
    repo = MemoryRepository()
    repo.add_karyawan(1, "Budi", role="Manager")
    repo.add_karyawan(2, "Siska", skills={1:"Senior"})
    repo.add_layanan(1, "Potong rambut", 1, 75000)
    with TestClient(create_app(SalonService(repo)), client=("127.0.0.1", 50000)) as client:
        exercise_gui_setup(client, repo, monkeypatch)
