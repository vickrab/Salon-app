from fastapi.testclient import TestClient

from app import SalonApp
from salon_pos.demo import create_demo_app
from test_booking_gui import LocalApi, settle


def select_first(table, app):
    rows = table.tree.get_children()
    assert rows
    table.tree.selection_set(rows[0])
    app.update()


def test_three_gui_modes_complete_flow(monkeypatch, tk_gc):
    client = TestClient(create_demo_app())
    customer_api = LocalApi(client)
    owner_api = LocalApi(client, {"X-API-Key": "owner-demo"})
    employee_api = LocalApi(client, {"X-Employee-Key": "sari-demo"})
    monkeypatch.setattr("views.messagebox.askyesno", lambda *a, **kw: True)
    customer = SalonApp(customer=True, api=customer_api)
    try:
        customer.withdraw()
        form = customer.pages["Booking"]
        settle(customer, form)
        form.name.insert(0, "Nia")
        form.phone.insert(0, "081234567890")
        form.arrival.set("Walk-in")
        form.change_arrival()
        form.submit_button.invoke()
        settle(customer, form)
        status = customer.pages["Status kunjungan"]
        assert "Menunggu" in status.summary.cget("text")
        receipt = {"id_reservasi": int(status.booking_id.get()), "booking_token": status.token.get()}
    finally:
        customer.destroy()

    owner = SalonApp(api=owner_api)
    try:
        owner.withdraw()
        queue = owner.pages["Antrean booking"]
        settle(owner, queue)
        select_first(queue.table, owner)
        queue.assign_button.invoke()
        form = owner.pages["Penugasan"]
        settle(owner, form)
        assert form.manager.get() == "Owner"
        form.price.delete(0, "end")
        form.price.insert(0, "150000")
        form.search_button.invoke()
        settle(owner, form)
        assert "Sari" in form.reason.cget("text")
        form.submit_button.invoke()
        settle(owner, form)
        jobs = owner.pages["Pekerjaan aktif"]
        assert len(jobs.jobs.tree.get_children()) == 1
        owner.show_page("Data karyawan")
        staff = owner.pages["Data karyawan"]
        settle(owner, staff)
        assert len(staff.employees.tree.get_children()) == 3
    finally:
        owner.destroy()

    employee = SalonApp(employee=True, api=employee_api)
    try:
        employee.withdraw()
        jobs = employee.pages["Pekerjaan & komisi"]
        settle(employee, jobs)
        select_first(jobs.jobs, employee)
        jobs.finish_button.invoke()
        settle(employee, jobs)
        assert "45,000.00" in jobs.summary.cget("text")
    finally:
        employee.destroy()

    customer = SalonApp(customer=True, api=customer_api)
    try:
        customer.withdraw()
        settle(customer, customer.pages["Booking"])
        status = customer.pages["Status kunjungan"]
        status.remember(receipt)
        customer.show_page("Status kunjungan")
        settle(customer, status)
        select_first(status.jobs, customer)
        status.rating.set("5")
        status.rate()
        settle(customer, status)
        assert status.jobs.tree.item(status.jobs.tree.get_children()[0], "values")[-1] == "5"
    finally:
        customer.destroy()

    owner = SalonApp(api=owner_api)
    try:
        owner.withdraw()
        settle(owner, owner.pages["Antrean booking"])
        jobs = owner.pages["Pekerjaan aktif"]
        jobs.status.set("Selesai, belum dibayar")
        owner.show_page("Pekerjaan aktif")
        settle(owner, jobs)
        select_first(jobs.jobs, owner)
        assert not jobs.payment_button.instate(["disabled"])
        jobs.payment_button.invoke()
        settle(owner, jobs)
        assert not jobs.jobs.tree.get_children()
        owner.show_page("Laporan")
        reports = owner.pages["Laporan"]
        settle(owner, reports)
        assert "150,000.00" in reports.summary.cget("text")
        assert "45,000.00" in reports.summary.cget("text")
        assert len(reports.finance.tree.get_children()) == 1
        assert len(reports.performance.tree.get_children()) == 2
    finally:
        owner.destroy()
    status = client.get(f"/bookings/{receipt['id_reservasi']}", headers={"X-Booking-Token": receipt["booking_token"]}).json()
    assert status["status_antrean"] == "Selesai" and status["pekerjaan"][0]["status_pembayaran"] == "Lunas"
