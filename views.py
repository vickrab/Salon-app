from datetime import date
from tkinter import ttk

class DataTable(ttk.Frame):
    def __init__(self, parent, columns, empty_message):
        super().__init__(parent, style="Fields.TFrame")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.tree = ttk.Treeview(
            self, columns=[key for key, _, _ in columns], show="headings", selectmode="browse",
        )
        self.tree.grid(row=0, column=0, sticky="nsew")
        for key, label, width in columns:
            self.tree.heading(key, text=label, anchor="w")
            self.tree.column(key, width=width, minwidth=width, stretch=True)

        vertical = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)

        self.empty_label = ttk.Label(self, text=empty_message, style="Field.TLabel")
        self.empty_label.grid(row=2, column=0, sticky="w", pady=(8, 0))
        self.set_rows(())

    def set_rows(self, rows):
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            self.tree.insert("", "end", values=row)
        if self.tree.get_children():
            self.empty_label.grid_remove()
        else:
            self.empty_label.grid()


class ActiveJobsPage(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, style="Card.TFrame", padding=24)
        ttk.Label(self, text="Daftar penugasan", style="CardTitle.TLabel").pack(anchor="w")
        self.status = ttk.Combobox(
            self, values=("Dalam proses", "Selesai, belum dibayar"), state="readonly", width=22,
        )
        self.status.current(0)
        self.status.pack(anchor="w", pady=(8, 12))

        actions = ttk.Frame(self, style="Fields.TFrame")
        actions.pack(side="bottom", fill="x", pady=(12, 0))
        ttk.Separator(actions, style="Form.TSeparator").pack(fill="x", pady=(0, 12))

        completion = ttk.Frame(actions, style="Fields.TFrame")
        completion.pack(fill="x", pady=(0, 8))
        ttk.Label(completion, text="Rating pelanggan (opsional)", style="Field.TLabel").pack(
            side="left", padx=(0, 8),
        )
        self.rating = ttk.Combobox(completion, values=(1, 2, 3, 4, 5), width=4, state="disabled")
        self.rating.pack(side="left")

        self.finish_button = ttk.Button(actions, text="Selesaikan", state="disabled")
        self.cancel_button = ttk.Button(actions, text="Batalkan", state="disabled")
        self.payment_button = ttk.Button(actions, text="Catat pembayaran", state="disabled")
        for button in (self.finish_button, self.cancel_button, self.payment_button):
            button.pack(side="left", padx=(0, 6))

        self.jobs = DataTable(self, (
            ("service", "Layanan", 112),
            ("employee", "Karyawan", 102),
            ("started", "Waktu mulai", 100),
            ("price", "Harga (Rp)", 90),
        ), "Belum ada penugasan untuk status ini.")
        self.jobs.pack(fill="both", expand=True)


class EmployeesPage(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, style="Card.TFrame", padding=24)
        ttk.Label(self, text="Daftar karyawan", style="CardTitle.TLabel").pack(
            anchor="w", pady=(0, 12),
        )
        self.employees = DataTable(self, (
            ("name", "Nama", 104),
            ("skills", "Skill", 112),
            ("availability", "Ketersediaan", 108),
            ("total", "Akumulasi (Rp)", 124),
            ("rating", "Rating rata-rata", 124),
            ("contact", "Kontak", 104),
        ), "Belum ada data karyawan.")
        self.employees.pack(fill="both", expand=True)


class ReportsPage(ttk.Frame):
    MONTHS = (
        "Januari", "Februari", "Maret", "April", "Mei", "Juni",
        "Juli", "Agustus", "September", "Oktober", "November", "Desember",
    )

    def __init__(self, parent):
        super().__init__(parent, style="Card.TFrame", padding=24)
        ttk.Label(self, text="Laporan bulanan", style="CardTitle.TLabel").pack(
            anchor="w", pady=(0, 12),
        )

        today = date.today()
        period = ttk.Frame(self, style="Fields.TFrame")
        period.pack(fill="x", pady=(0, 12))
        ttk.Label(period, text="Bulan", style="Field.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(period, text="Tahun", style="Field.TLabel").grid(row=0, column=1, sticky="w")
        self.month = ttk.Combobox(period, values=self.MONTHS, width=12, state="readonly")
        self.month.current(today.month - 1)
        self.month.grid(row=1, column=0, padx=(0, 8), sticky="w")
        self.year = ttk.Spinbox(period, from_=1, to=9999, width=6)
        self.year.set(today.year)
        self.year.grid(row=1, column=1, padx=(0, 8), sticky="w")
        self.show_button = ttk.Button(period, text="Tampilkan", state="disabled")
        self.show_button.grid(row=1, column=2, sticky="w")

        self.sections = ttk.Notebook(self)
        self.sections.pack(fill="both", expand=True)
        self.finance = DataTable(self.sections, (
            ("service", "Layanan", 104),
            ("finished", "Selesai", 80),
            ("service_total", "Nilai layanan (Rp)", 138),
            ("paid", "Pembayaran (Rp)", 136),
            ("commission", "Komisi (Rp)", 104),
        ), "Belum ada data keuangan untuk periode ini.")
        self.performance = DataTable(self.sections, (
            ("employee", "Karyawan", 120),
            ("finished", "Pekerjaan selesai", 136),
            ("rating", "Rating rata-rata", 124),
            ("commission", "Komisi (Rp)", 104),
        ), "Belum ada data kinerja untuk periode ini.")
        self.sections.add(self.finance, text="Keuangan", padding=8)
        self.sections.add(self.performance, text="Kinerja", padding=8)
