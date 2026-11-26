import tkinter as tk
from tkinter import ttk

from views import ActiveJobsPage, EmployeesPage, ReportsPage


class AssignmentForm(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, style="Card.TFrame", padding=36)
        ttk.Label(self, text="Detail layanan", style="CardTitle.TLabel").pack(
            anchor="w", pady=(0, 26),
        )

        ttk.Label(self, text="Nama layanan", style="Field.TLabel").pack(anchor="w")
        ttk.Entry(self, style="Form.TEntry").pack(fill="x", pady=(8, 20))

        ttk.Label(self, text="Harga layanan (Rp)", style="Field.TLabel").pack(anchor="w")
        ttk.Entry(self, style="Form.TEntry").pack(fill="x", pady=(8, 0))

        ttk.Separator(self, style="Form.TSeparator").pack(fill="x", pady=(28, 21))
        ttk.Button(
            self, text="Cari karyawan", style="Search.TButton", state="disabled",
        ).pack(anchor="w")


class SalonApp(tk.Tk):
    PAGES = {
        "Penugasan": AssignmentForm,
        "Pekerjaan aktif": ActiveJobsPage,
        "Data karyawan": EmployeesPage,
        "Laporan": ReportsPage,
    }

    def __init__(self):
        super().__init__()
        self.title("Salon POS")
        self.geometry("1000x644")
        self.minsize(740, 540)
        self.configure_styles()

        sidebar = ttk.Frame(self, style="Sidebar.TFrame", width=232, padding=(16, 20))
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        ttk.Label(sidebar, text="Salon POS", style="Brand.TLabel").pack(
            anchor="w", padx=24, pady=(0, 20),
        )
        self.navigation = {}
        for page in self.PAGES:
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

        self.pages = {name: page_class(content) for name, page_class in self.PAGES.items()}
        self.visible_page = None
        self.show_page("Penugasan")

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


if __name__ == "__main__":
    SalonApp().mainloop()
