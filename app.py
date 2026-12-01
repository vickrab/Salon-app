import os
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk

from ui_theme import configure_styles
from views import LoginPage
from employee_views import IncomePage, FeedbackPage, ShiftPage
from live_views import LivePage, DashboardPage, ManagementPage
from booking_views import BookingPage, BookingStatusPage


class SalonApp(tk.Tk):
    def __init__(self, *, customer=False, employee=False, api=None):
        # Bundled Windows Python can miss Tcl/Tk's location when launched from a venv.
        for variable, folder in (("TCL_LIBRARY", f"tcl{tk.TclVersion}"), ("TK_LIBRARY", f"tk{tk.TkVersion}")):
            library = Path(sys.base_prefix) / "tcl" / folder
            if library.is_dir():
                os.environ.setdefault(variable, str(library))
        super().__init__()
        self._refresh_timer = None
        self.customer_mode = customer
        self.employee_mode = employee
        role = ("Customer" if customer else "Karyawan" if employee else "Owner") if api is not None else "Login"
        self.title("Salon POS - " + role)
        self.geometry("1280x820")
        self.minsize(1000, 700)
        configure_styles(self)

        sidebar = ttk.Frame(self, style="Sidebar.TFrame", width=220, padding=(20, 32))
        self.sidebar = sidebar
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        ttk.Label(sidebar, text="S /", style="BrandMark.TLabel").pack(anchor="w",padx=12,pady=(0,12))
        ttk.Label(sidebar, text="Salon POS", style="Brand.TLabel").pack(
            anchor="w", padx=12, pady=(0, 4),
        )
        ttk.Label(sidebar, text="Ruang untuk merawat.", style="SidebarCaption.TLabel").pack(
            anchor="w", padx=12, pady=(0, 32))
        ttk.Label(sidebar, text="RUANG KERJA", style="SidebarCaption.TLabel").pack(
            anchor="w", padx=12, pady=(0, 10))
        self.role_label = ttk.Label(sidebar, text="Akses " + role, style="SidebarCaption.TLabel")
        self.role_label.pack(side="bottom", anchor="w", padx=12)
        self.navigation = {}

        content = ttk.Frame(self, style="Page.TFrame", padding=(28, 24))
        self.content = content
        content.pack(side="left", fill="both", expand=True)

        ttk.Label(content,text="SALON / RUANG KERJA",style="Eyebrow.TLabel").pack(anchor="w",pady=(0,8))
        self.page_title = ttk.Label(content, style="Heading.TLabel")
        self.page_title.pack(anchor="w")
        self.page_description = ttk.Label(content, style="PageSubtitle.TLabel", wraplength=740)
        self.page_description.pack(anchor="w", pady=(6, 0))

        self.pages = {}
        self.visible_page = None
        self.login_page = None
        self.session_api = None
        self.logout_button = None
        if api is not None:
            self.open_workspace(api)
        else:
            self.show_login()
        self._refresh_timer = self.after(5000, self.refresh_visible)

    def show_login(self):
        if self.session_api is not None:
            self.session_api.headers.clear()
            self.session_api = None
        for page in self.pages.values():
            page.destroy()
        for button in self.navigation.values():
            button.destroy()
        self.pages.clear()
        self.navigation.clear()
        if self.logout_button is not None:
            self.logout_button.destroy()
            self.logout_button = None
        self.title("Salon POS - Login")
        self.role_label.configure(text="Masuk ke akunmu")
        self.page_title.configure(text="Selamat datang")
        self.page_description.configure(text="Satu tempat untuk layanan, tim, dan perkembangan salonmu.")
        self.login_page = LoginPage(self.content, on_login=self.open_workspace)
        self.login_page.place(relx=0.5, rely=0.56, anchor="center", width=490)
        self.visible_page = self.login_page
        self.login_page.refresh()

    def open_workspace(self, api, user=None):
        if self.login_page is not None:
            self.login_page.destroy()
            self.login_page = None
            self.visible_page = None
        if user is not None:
            self.customer_mode = user["role"] == "customer"
            self.employee_mode = user["role"] == "employee"
            self.session_api = api
            role = {"owner": "Owner", "manager": "Manager", "employee": "Karyawan", "customer": "Customer"}[user["role"]]
            self.title("Salon POS - " + role)
            self.role_label.configure(text=role + " | " + user["username"])
            self.logout_button = ttk.Button(self.sidebar, text="Keluar akun", style="Nav.TButton", command=self.logout)
            self.logout_button.pack(side="bottom", fill="x", pady=(12, 0))
        if self.customer_mode:
            pages = {"Booking": lambda p: BookingPage(p, api, self.booked),
                     "Status kunjungan": lambda p: BookingStatusPage(p, api)}
        elif self.employee_mode:
            pages = {"Income": lambda p: IncomePage(p, api), "Feedback": lambda p: FeedbackPage(p, api),
                     "Shift": lambda p: ShiftPage(p, api)}
        else:
            pages = {"Live": lambda p: LivePage(p, api)}
            if user is None or user["role"] == "owner":
                pages.update({"Dashboard": lambda p: DashboardPage(p, api),
                              "Management": lambda p: ManagementPage(p, api)})

        for index,page in enumerate(pages,1):
            button = ttk.Button(self.sidebar, text=f"{index:02d}   {page}", style="Nav.TButton",
                                command=lambda name=page: self.show_page(name))
            button.pack(fill="x", pady=(0, 8))
            self.navigation[page] = button
        self.pages = {name: factory(self.content) for name, factory in pages.items()}
        self.show_page(next(iter(pages)))

    def logout(self):
        if self.visible_page.busy:
            return
        self.visible_page.request("POST", "/auth/logout", lambda result: self.show_login())

    def booked(self, row):
        self.pages["Status kunjungan"].remember(row)
        self.show_page("Status kunjungan")

    def refresh_visible(self):
        if getattr(self.visible_page, "auto_refresh", False) and not self.visible_page.busy:
            self.visible_page.refresh()
        self._refresh_timer = self.after(5000, self.refresh_visible)

    def destroy(self):
        if getattr(self, "_refresh_timer", None):
            self.after_cancel(self._refresh_timer)
        super().destroy()

    def show_page(self, name):
        self.page_title.configure(text=name)
        self.page_description.configure(text={
            "Live": "Registrasi customer, layanan yang sedang berjalan, dan pembayaran.",
            "Dashboard": "Pemasukan, layanan, tamu tidak terlayani, dan performa tim.",
            "Management": "Riwayat customer, penghasilan bulanan karyawan, dan akun staf.",
            "Booking": "Pilih perawatan dan rencanakan kunjunganmu.",
            "Status kunjungan": "Ikuti proses layanan dan berikan penilaian setelah selesai.",
            "Income": "Komisi dan riwayat aktivitas pekerjaanmu, diperbarui otomatis.",
            "Feedback": "Rating dan feedback customer untuk layanan yang kamu kerjakan.",
            "Shift": "Ajukan libur dan lihat jadwal yang sudah tercatat.",
        }[name])
        for page, button in self.navigation.items():
            button.state(["selected" if page == name else "!selected"])

        if self.visible_page is not None:
            self.visible_page.pack_forget()
        self.visible_page = self.pages[name]
        self.visible_page.pack(fill="both", expand=True, pady=(18, 0))
        if hasattr(self.visible_page, "refresh"):
            self.visible_page.refresh()


if __name__ == "__main__":
    SalonApp().mainloop()
