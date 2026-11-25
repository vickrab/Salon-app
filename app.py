import tkinter as tk
from tkinter import ttk


class AssignmentForm(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, style="Card.TFrame", padding=22)
        ttk.Label(self, text="Detail layanan", style="CardTitle.TLabel").pack(
            anchor="w", pady=(0, 18),
        )

        ttk.Label(self, text="Nama layanan", style="Field.TLabel").pack(anchor="w")
        ttk.Entry(self).pack(fill="x", pady=(5, 14), ipady=4)

        ttk.Label(self, text="Harga layanan (Rp)", style="Field.TLabel").pack(anchor="w")
        ttk.Entry(self).pack(fill="x", pady=(5, 18), ipady=4)

        ttk.Button(self, text="Cari karyawan", state="disabled").pack(anchor="w")


class SalonApp(tk.Tk):
    PAGES = ("Penugasan", "Pekerjaan aktif", "Data karyawan", "Laporan")

    def __init__(self):
        super().__init__()
        self.title("Salon POS")
        self.geometry("840x540")
        self.minsize(660, 460)
        self.configure_styles()

        sidebar = ttk.Frame(self, style="Sidebar.TFrame", padding=(18, 24))
        sidebar.pack(side="left", fill="y")

        ttk.Label(sidebar, text="Salon POS", style="Brand.TLabel").pack(
            anchor="w", padx=10, pady=(0, 26),
        )
        self.navigation = {}
        for page in self.PAGES:
            button = ttk.Button(
                sidebar, text=page, style="Nav.TButton",
                command=lambda name=page: self.show_page(name),
            )
            button.pack(fill="x", pady=2)
            self.navigation[page] = button

        content = ttk.Frame(self, style="Page.TFrame", padding=(28, 24))
        content.pack(side="left", fill="both", expand=True)

        self.page_title = ttk.Label(content, style="Heading.TLabel")
        self.page_title.pack(anchor="w")

        self.assignment_form = AssignmentForm(content)
        self.placeholder = ttk.Label(
            content, text="Dalam pengembangan", style="Page.TLabel",
        )
        self.show_page("Penugasan")

    def configure_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")

        sidebar = "#203C32"
        canvas = "#F6F4EF"
        ink = "#20342D"

        style.configure("Sidebar.TFrame", background=sidebar)
        style.configure(
            "Brand.TLabel", background=sidebar, foreground="white",
            font=("TkDefaultFont", 18, "bold"),
        )
        style.configure(
            "Nav.TButton", background=sidebar, foreground="#F2F6F3",
            padding=(11, 9), anchor="w", borderwidth=0,
        )
        style.map(
            "Nav.TButton",
            background=[("selected", "#3C5F50"), ("active", "#345247")],
            foreground=[("active", "white")],
        )

        style.configure("Page.TFrame", background=canvas)
        style.configure("Page.TLabel", background=canvas, foreground="#52655C")
        style.configure(
            "Heading.TLabel", background=canvas, foreground=ink,
            font=("TkDefaultFont", 24, "bold"),
        )
        style.configure("Card.TFrame", background="white")
        style.configure("Field.TLabel", background="white", foreground=ink)
        style.configure(
            "CardTitle.TLabel", background="white", foreground=ink,
            font=("TkDefaultFont", 13, "bold"),
        )

    def show_page(self, name):
        self.page_title.configure(text=name)
        for page, button in self.navigation.items():
            button.state(["selected" if page == name else "!selected"])

        if name == "Penugasan":
            self.placeholder.pack_forget()
            self.assignment_form.pack(fill="x", pady=(16, 0))
        else:
            self.assignment_form.pack_forget()
            self.placeholder.pack(anchor="w", pady=(8, 0))


if __name__ == "__main__":
    SalonApp().mainloop()
