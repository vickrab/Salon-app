import tkinter as tk
from tkinter import ttk

class SalonApp(tk.Tk):
    PAGES = ("Penugasan", "Pekerjaan aktif", "Data karyawan", "Laporan")

    def __init__(self):
        super().__init__()
        self.title("Salon POS")
        self.geometry("720x480")

        sidebar = ttk.Frame(self, padding=12)
        sidebar.pack(side="left", fill="y")

        content = ttk.Frame(self, padding=24)
        content.pack(side="left", fill="both", expand=True)

        self.page_title = ttk.Label(content, font=("TkDefaultFont", 18, "bold"))
        self.page_title.pack(anchor="w")
        ttk.Label(content, text="Dalam pengembangan").pack(anchor="w", pady=(8, 0))

        for page in self.PAGES:
            ttk.Button(sidebar, text=page, command=lambda name=page: self.show_page(name)).pack(
                fill="x", pady=2,
            )

        self.show_page(self.PAGES[0])

    def show_page(self, name):
        self.page_title.configure(text=name)


if __name__ == "__main__":
    SalonApp().mainloop()
