"""Capture real Tk windows with synthetic data; never connects to the salon database."""
from datetime import datetime, timedelta
from pathlib import Path
import gc
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT / "tests"))

from PIL import ImageGrab, ImageStat
from fastapi.testclient import TestClient
from app import SalonApp
from salon_pos.api import create_app
from salon_pos.auth import AuthService
from salon_pos.client import SalonApi
from salon_pos.memory_repo import MemoryRepository
from salon_pos.service import SalonService, SALON_TZ
from test_booking_gui import LocalApi, settle


def main():
    if sys.platform != "win32":
        raise SystemExit("Capture ini memakai jendela Windows. Jalankan di Windows dengan desktop aktif.")
    output = ROOT / "docs" / "screenshots"
    output.mkdir(parents=True,exist_ok=True)
    repo = MemoryRepository()
    repo.add_karyawan(9,"Manager",role="Manager")
    repo.add_karyawan(1,"Sari",skills={1:"Senior",2:"Senior"})
    repo.add_karyawan(2,"Dewi",skills={1:"Senior"})
    repo.add_karyawan(3,"Nadia",skills={1:"Junior"})
    repo.add_layanan(1,"Potong & penataan rambut",1,175000)
    repo.add_layanan(2,"Creambath & perawatan",2,225000)
    auth = AuthService(repo)
    for name,role,staff in (("owner","owner",None),("sari","employee",1)):
        auth.create_account(name,"SalonDemo123!",role,staff)
    service = SalonService(repo)
    now = datetime.now(SALON_TZ).replace(tzinfo=None)
    for i,name in enumerate(("Alya Putri","Nina Lestari","Maya Sari","Anisa","Tasya","Dinda","Laras","Putri")):
        service_id = 1 if i % 3 == 0 else 2
        visit = service.live_preview(name,None,service_id)
        job = service.live_register(name,None,service_id,visit["karyawan"]["id_karyawan"])
        repo.live_pay(job["id_transaksi"],"Debit")
        repo.live_close(job["id_transaksi"],{job["id_penugasan"]:{"rating":5 if i != 1 else 4,
            "feedback":"Pelayanannya ramah dan teliti. Hasil rambut terasa lebih lembut. " * (4 if i == 7 else 1)}})
        repo.tugas[job["id_penugasan"]]["waktu_selesai"] = now-timedelta(days=7-i)
        repo.transaksi[job["id_transaksi"]]["waktu_bayar"] = now-timedelta(days=7-i)
    repo.request_leave(1,now.date()+timedelta(days=9))
    service.live_register("Citra Amelia",None,1,service.live_preview("Citra Amelia",None,1)["karyawan"]["id_karyawan"])
    gc.disable()
    with TestClient(create_app(service),client=("127.0.0.1",50000)) as client:
        with patch.object(SalonApi,"request",lambda api,method,path,**kw:LocalApi(client,api.headers).request(method,path,**kw)):
            app = SalonApp()
            errors = []
            app.report_callback_exception = lambda *args:errors.append(str(args[1]))
            def capture(name,window=None):
                settle(app,app.visible_page)
                target = window or app
                app.update_idletasks()
                app.update()
                image = ImageGrab.grab(window=int(target.frame(),16))
                assert min(image.size) > 250 and max(ImageStat.Stat(image).stddev) > 10,"Blank screenshot"
                image.save(output / f"{name}.png")
                assert not errors,errors
                print(f"Captured {name}: {image.width}x{image.height}",flush=True)
            def login(name):
                settle(app,app.login_page)
                app.login_page.username.insert(0,name)
                app.login_page.password.insert(0,"SalonDemo123!")
                app.login_page.submit_button.invoke()
                settle(app,app.visible_page)
            try:
                capture("login")
                login("owner")
                live = app.pages["Live"]
                live.name.insert(0,"Alya Putri")
                live.email.insert(0,"alya@example.com")
                capture("owner-live")
                live.confirm_button.invoke()
                capture("owner-recommendation")
                live.reset()
                live.tabs.select(1)
                capture("owner-ongoing")
                live.open_payment(live.ongoing_rows[0])
                payment = live.payment_dialog
                capture("owner-payment",payment)
                payment.pay_button.invoke()
                settle(app,payment.page)
                _,rating,feedback = payment.reviews[0]
                rating.set("5")
                feedback.insert("1.0","Pelayanannya ramah dan teliti. Hasil rambut sesuai yang diinginkan. " * 3)
                capture("owner-checkout-feedback",payment)
                payment.submit_button.invoke()
                settle(app,live)
                assert not payment.winfo_exists() and not live.ongoing_rows
                live.tabs.select(0)
                settle(app,live)
                for field in (live.name,live.phone,live.email):
                    field.delete(0,"end")
                live.name.insert(0,"Dina Contoh")
                live.phone.insert(0,"081234567891")
                live.email.insert(0,"dina@example.com")
                live.confirm_button.invoke()
                settle(app,live)
                live.unhandle_button.invoke()
                from history_views import ReasonDialog, HistoryEditDialog
                reason = next(w for w in live.winfo_children() if isinstance(w,ReasonDialog))
                reason.reason.insert("1.0","Customer tidak bersedia menunggu giliran perawatan.")
                capture("owner-failure-reason",reason)
                reason.save_button.invoke()
                settle(app,live)
                app.show_page("Dashboard")
                capture("owner-dashboard")
                app.pages["Dashboard"].charts.canvas.yview_moveto(.36)
                capture("owner-dashboard-performance")
                dashboard = app.pages["Dashboard"]
                dashboard.charts.canvas.yview_moveto(1)
                dashboard.failed_table.tree.selection_set(dashboard.failed_table.tree.get_children()[0])
                capture("owner-failed-visits")
                app.show_page("Management")
                management = app.pages["Management"]
                settle(app,management)
                customers = management.customers
                customers.search.insert(0,"Dina Contoh")
                customers.refresh()
                settle(app,customers)
                customers.people.tree.selection_set(customers.people.tree.get_children()[0])
                settle(app,customers)
                customers.history.tree.selection_set(customers.history.tree.get_children()[0])
                app.update()
                customers.edit_button.invoke()
                edit = next(w for w in customers.winfo_children() if isinstance(w,HistoryEditDialog))
                settle(app,edit.page)
                edit.reason.insert("1.0","Menambahkan penjelasan hasil konfirmasi customer.")
                capture("owner-history-edit",edit)
                edit.save_button.invoke()
                settle(app,customers)
                management.tabs.select(1)
                settle(app,management)
                people = management.employees.people.tree
                people.selection_set(next(i for i in people.get_children() if int(people.item(i,"values")[0]) == 3))
                settle(app,management)
                management.employees.accounts()
                import tkinter as tk
                account = next(w for w in management.employees.winfo_children() if isinstance(w,tk.Toplevel))
                capture("create-account",account)
                account.destroy()
                people.selection_set(next(i for i in people.get_children() if int(people.item(i,"values")[0]) == 1))
                capture("owner-management")
                app.geometry("1000x700")
                capture("owner-management-compact")
                app.geometry("1280x820")
                management.employees.details.select(2)
                capture("owner-income-history")
                management.tabs.select(2)
                settle(app,management)
                services = management.services
                services.add()
                add_service = services.dialog
                settle(app,add_service.page)
                for key,value in (("nama_layanan","Penataan rambut"),("kategori","Rambut"),("harga_dasar","125000")):
                    add_service.fields[key].insert(0,value)
                capture("owner-add-service",add_service)
                add_service.submit_button.invoke()
                settle(app,services)
                services.price.delete(0,"end")
                services.price.insert(0,"137500")
                services.save_button.invoke()
                settle(app,services)
                capture("owner-services")
                app.geometry("1000x700")
                capture("owner-services-compact")
                app.geometry("1280x820")
                app.logout_button.invoke()
                login("sari")
                capture("employee-income")
                app.show_page("Feedback")
                settle(app,app.visible_page)
                page = app.pages["Feedback"]
                page.table.tree.selection_set(page.table.tree.get_children()[0])
                capture("employee-feedback")
                app.geometry("1000x700")
                capture("employee-feedback-compact")
                app.geometry("1280x820")
                app.show_page("Shift")
                capture("employee-shift")
                assert not errors,errors
            finally:
                app.destroy()
                gc.collect()
                gc.enable()


if __name__ == "__main__":
    main()
