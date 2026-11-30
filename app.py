import os
from pathlib import Path
import sys
import tkinter as tk
from tkinter import simpledialog, ttk

from views import ActiveJobsPage, EmployeesPage, ReportsPage
from booking_views import AssignmentForm, BookingPage, BookingQueuePage, BookingStatusPage
from salon_pos.client import SalonApi


class SalonApp(tk.Tk):
    def __init__(self, *, customer=False, employee=False, api=None):
        # Bundled Windows Python can miss Tcl/Tk's location when launched from a venv.
        for variable, folder in (("TCL_LIBRARY", f"tcl{tk.TclVersion}"), ("TK_LIBRARY", f"tk{tk.TkVersion}")):
            library = Path(sys.base_prefix) / "tcl" / folder
            if library.is_dir():
                os.environ.setdefault(variable, str(library))
        super().__init__()
        self._refresh_timer = None
        role = "Customer" if customer else "Karyawan" if employee else "Owner"
        self.title("Salon POS - " + role)
        if api is None:
            key = None
            if not customer:
                key = os.getenv("EMPLOYEE_API_KEY" if employee else "MANAGER_API_KEY")
                if not key:
                    self.withdraw()
                    key = simpledialog.askstring("Akses " + role, "Masukkan kunci akses " + role.lower(), show="*", parent=self)
                    if not key:
                        self.destroy()
                        return
                    self.deiconify()
            api = SalonApi(owner=not customer and not employee, employee=employee, key=key)
        if customer:
            pages = {"Booking": lambda p: BookingPage(p, api, self.booked),
                     "Status kunjungan": lambda p: BookingStatusPage(p, api)}
        elif employee:
            pages = {"Pekerjaan & komisi": lambda p: ActiveJobsPage(p, api, employee=True)}
        else:
            pages = {
                "Antrean booking": lambda p: BookingQueuePage(p, api, self.open_assignment),
                "Penugasan": lambda p: AssignmentForm(p, api, lambda: self.show_page("Pekerjaan aktif")),
                "Pekerjaan aktif": lambda p: ActiveJobsPage(p, api),
                "Data karyawan": lambda p: EmployeesPage(p, api),
                "Laporan": lambda p: ReportsPage(p, api),
            }
        self.geometry("1100x740")
        self.minsize(1000, 700)
        self.configure_styles()

        sidebar = ttk.Frame(self, style="Sidebar.TFrame", width=232, padding=(16, 20))
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        ttk.Label(sidebar, text="Salon POS", style="Brand.TLabel").pack(
            anchor="w", padx=24, pady=(0, 20),
        )
        self.navigation = {}
        for page in pages:
            button = ttk.Button(
                sidebar, text=page, style="Nav.TButton",
                command=lambda name=page: self.show_page(name),
            )
            button.pack(fill="x", pady=(0, 4))
            self.navigation[page] = button

        content = ttk.Frame(self, style="Page.TFrame", padding=(42, 20))
        content.pack(side="left", fill="both", expand=True)

        self.page_title = ttk.Label(content, style="Heading.TLabel")
        self.page_title.pack(anchor="w")

        self.pages = {name: page_class(content) for name, page_class in pages.items()}
        self.visible_page = None
        self.show_page(next(iter(pages)))
        self._refresh_timer = self.after(5000, self.refresh_visible)

    def booked(self, row):
        self.pages["Status kunjungan"].remember(row)
        self.show_page("Status kunjungan")

    def open_assignment(self, row):
        self.pages["Penugasan"].set_booking(row)
        self.show_page("Penugasan")

    def refresh_visible(self):
        if getattr(self.visible_page, "auto_refresh", False) and not self.visible_page.busy:
            self.visible_page.refresh()
        self._refresh_timer = self.after(5000, self.refresh_visible)

    def destroy(self):
        if getattr(self, "_refresh_timer", None):
            self.after_cancel(self._refresh_timer)
        # Release Tk images on the GUI thread before a network worker can collect them.
        if hasattr(self, "nav_backgrounds"):
            self.nav_backgrounds.clear()
            self.card_background = None
        super().destroy()

    def configure_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")

        sidebar = "#696969"
        canvas = "#D7D7D7"
        ink = "#252525"

        style.configure("Sidebar.TFrame", background=sidebar)
        style.configure(
            "Brand.TLabel", background=sidebar, foreground="white",
            font=("TkDefaultFont", 20, "bold"),
        )
        style.configure(
            "Nav.TButton", foreground="#F7F7F7", focuscolor="#D7D7D7",
            padding=(20, 8), anchor="w",
        )
        style.map(
            "Nav.TButton",
            foreground=[("active", "white")],
        )
        self.nav_backgrounds = [
            self.rounded_background(color, color, background=sidebar, radius=5)
            for color in (sidebar, "#454545", "#595959")
        ]
        normal, selected, hover = self.nav_backgrounds
        style.element_create(
            "Nav.background", "image", normal, ("selected", selected), ("active", hover),
            border=5, sticky="nsew",
        )
        style.layout("Nav.TButton", [
            ("Nav.background", {"sticky": "nsew", "children": [
                ("Button.focus", {"sticky": "nsew", "children": [
                    ("Button.padding", {"sticky": "nsew", "children": [
                        ("Button.label", {"sticky": "nsew"}),
                    ]}),
                ]}),
            ]}),
        ])

        style.configure("Page.TFrame", background=canvas)
        style.configure(
            "Heading.TLabel", background=canvas, foreground=ink,
            font=("TkDefaultFont", 28, "bold"),
        )
        self.card_background = self.rounded_background(
            "#FFFFFF", "#BDBDBD", background=canvas, radius=7,
        )
        style.element_create(
            "Card.background", "image", self.card_background, border=7, sticky="nsew",
        )
        style.layout("Card.TFrame", [("Card.background", {"sticky": "nsew"})])
        style.configure("Fields.TFrame", background="white")
        style.configure("Field.TLabel", background="white", foreground=ink)
        style.configure(
            "CardTitle.TLabel", background="white", foreground=ink,
            font=("TkDefaultFont", 16, "bold"),
        )
        style.configure(
            "Form.TEntry", padding=(10, 10), fieldbackground="white", foreground=ink,
            bordercolor="#A0A0A0", lightcolor="white", darkcolor="white",
        )
        style.map("Form.TEntry", bordercolor=[("focus", "#565656")])
        style.configure("Form.TSeparator", background="#CCCCCC")
        style.configure(
            "Search.TButton", padding=(24, 10), bordercolor="#AAAAAA",
            lightcolor="#CCCCCC", darkcolor="#CCCCCC", relief="flat",
        )
        style.map(
            "Search.TButton", background=[("disabled", "#CCCCCC")],
            foreground=[("disabled", "#666666")],
        )

    def rounded_background(self, fill, outline, *, background, radius):
        size = 2 * radius + 1
        image = tk.PhotoImage(master=self, width=size, height=size)
        image.put(background, to=(0, 0, size, size))
        for y in range(size):
            for x in range(size):
                distance = (x - radius) ** 2 + (y - radius) ** 2
                if distance <= radius ** 2:
                    image.put(fill if distance <= (radius - 1) ** 2 else outline, (x, y))
        return image

    def show_page(self, name):
        self.page_title.configure(text=name)
        for page, button in self.navigation.items():
            button.state(["selected" if page == name else "!selected"])

        if self.visible_page is not None:
            self.visible_page.pack_forget()
        self.visible_page = self.pages[name]
        self.visible_page.pack(fill="both", expand=name != "Penugasan", pady=(20, 0))
        if hasattr(self.visible_page, "refresh"):
            self.visible_page.refresh()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Salon POS desktop")
    roles = parser.add_mutually_exclusive_group()
    roles.add_argument("--customer", action="store_true", help="Buka form booking customer")
    roles.add_argument("--employee", action="store_true", help="Buka pekerjaan dan komisi karyawan")
    args = parser.parse_args()
    SalonApp(customer=args.customer, employee=args.employee).mainloop()
