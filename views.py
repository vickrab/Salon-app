from calendar import monthrange
from datetime import date
from decimal import Decimal
from queue import Empty, Queue
from threading import Thread
from tkinter import messagebox, ttk


class ApiPage(ttk.Frame):
    """Network I/O runs outside Tk; widget updates stay on the Tk thread."""
    def __init__(self, parent, api):
        super().__init__(parent, style="Card.TFrame", padding=24)
        self.api = api
        self.busy = False
        self._poll_id = None
        self.message = ttk.Label(self, style="Field.TLabel", wraplength=580)
        self.message.pack(side="bottom", fill="x", pady=(12, 0))

    def request(self, method, path, on_success, **kwargs):
        if self.busy:
            return
        self.busy = True
        self.message.configure(text="Menghubungi server...")
        result = Queue()

        def work():
            try:
                result.put((True, self.api.request(method, path, **kwargs)))
            except Exception as exc:
                result.put((False, str(exc)))

        def poll():
            try:
                ok, value = result.get_nowait()
            except Empty:
                self._poll_id = self.after(50, poll)
                return
            self._poll_id = None
            self.busy = False
            self.message.configure(text="" if ok else value)
            if ok:
                on_success(value)

        Thread(target=work, daemon=True).start()
        self._poll_id = self.after(50, poll)

    def destroy(self):
        if self._poll_id:
            self.after_cancel(self._poll_id)
        super().destroy()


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
        selection = self.tree.selection()
        selected = self.tree.item(selection[0], "values")[0] if selection else None
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            item = self.tree.insert("", "end", values=row)
            if selected is not None and str(row[0]) == selected:
                self.tree.selection_set(item)
        if self.tree.get_children():
            self.empty_label.grid_remove()
        else:
            self.empty_label.grid()


def rupiah(value):
    return f"Rp {Decimal(str(value)):,.2f}"


class ActiveJobsPage(ApiPage):
    auto_refresh = True

    def __init__(self, parent, api, *, employee=False):
        super().__init__(parent, api)
        self.employee = employee
        self.rows = {}
        self.summary = ttk.Label(self, style="Field.TLabel", wraplength=650)
        self.summary.pack(fill="x", pady=(0, 12))
        filters = ttk.Frame(self, style="Fields.TFrame")
        filters.pack(fill="x", pady=(0, 12))
        self.status = ttk.Combobox(filters, values=("Semua", "Proses", "Selesai, belum dibayar", "Lunas", "Dibatalkan"), state="readonly", width=24)
        self.status.set("Semua" if employee else "Proses")
        self.status.pack(side="left")
        self.status.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Button(filters, text="Muat ulang", command=self.refresh).pack(side="left", padx=8)
        actions = ttk.Frame(self, style="Fields.TFrame")
        actions.pack(side="bottom", fill="x", pady=(12, 0))
        self.finish_button = ttk.Button(actions, text="Selesaikan pekerjaan", command=self.finish, state="disabled")
        self.finish_button.grid(row=0, column=0, sticky="w", padx=(0, 8), pady=5)
        if not employee:
            self.rating = ttk.Combobox(actions, values=("", 1, 2, 3, 4, 5), width=5, state="readonly")
            ttk.Label(actions, text="Rating (opsional)", style="Field.TLabel").grid(row=0, column=1)
            self.rating.grid(row=0, column=2, padx=8)
            self.cancel_button = ttk.Button(actions, text="Batalkan pekerjaan", command=self.cancel, state="disabled")
            self.cancel_button.grid(row=0, column=3)
            self.method = ttk.Combobox(actions, values=("Tunai", "QRIS", "Debit", "Transfer"), width=12, state="readonly")
            self.method.set("Tunai")
            self.method.grid(row=1, column=0, sticky="w")
            self.payment_button = ttk.Button(actions, text="Catat pembayaran", command=self.pay, state="disabled")
            self.payment_button.grid(row=1, column=1, columnspan=2, sticky="w")
        self.jobs = DataTable(self, (
            ("id", "No.", 45), ("service", "Layanan", 110), ("employee", "Karyawan", 100),
            ("customer", "Customer", 100), ("status", "Pekerjaan", 90), ("payment", "Pembayaran", 100),
            ("price", "Nilai layanan", 115), ("commission", "Komisi", 110), ("time", "Mulai", 145),
        ), "Belum ada pekerjaan untuk filter ini.")
        self.jobs.pack(fill="both", expand=True)
        self.jobs.tree.bind("<<TreeviewSelect>>", self.select)

    def selected(self):
        selection = self.jobs.tree.selection()
        return self.rows.get(int(self.jobs.tree.item(selection[0], "values")[0])) if selection else None

    def select(self, event=None):
        row = self.selected()
        active = row and row["status_tugas"] == "Proses"
        self.finish_button.state(["!disabled" if active else "disabled"])
        if not self.employee:
            self.cancel_button.state(["!disabled" if active else "disabled"])
            payable = row and row["status_tugas"] == "Selesai" and row["status_pembayaran"] == "Belum Lunas"
            if payable:
                payable = not any(j["id_transaksi"] == row["id_transaksi"] and j["status_tugas"] == "Proses" for j in self.rows.values())
            self.payment_button.state(["!disabled" if payable else "disabled"])
            if row:
                self.summary.configure(text=f"Transaksi #{row['id_transaksi']} - total tagihan {rupiah(row['total_tagihan'])}")

    def refresh(self):
        def loaded(result):
            rows = result["pekerjaan"] if self.employee else result
            self.rows = {r["id_penugasan"]: r for r in rows}
            if self.employee:
                self.summary.configure(text=f"{result['karyawan']['nama']} | Nilai layanan selesai: {rupiah(result['total_nilai'])}\n"
                    f"Komisi tercatat: {rupiah(result['total_komisi'])} | Dari transaksi lunas: {rupiah(result['komisi_transaksi_lunas'])}\n"
                    "Komisi tercatat belum berarti sudah ditransfer kepada karyawan.")
            status = self.status.get()
            shown = [r for r in rows if status == "Semua" or
                     status == "Proses" and r["status_tugas"] == "Proses" or
                     status == "Selesai, belum dibayar" and r["status_tugas"] == "Selesai" and r["status_pembayaran"] == "Belum Lunas" or
                     status == "Lunas" and r["status_pembayaran"] == "Lunas" or
                     status == "Dibatalkan" and r["status_tugas"] == "Dibatalkan"]
            self.jobs.set_rows((r["id_penugasan"], r["nama_layanan"], r["nama_karyawan"], r["nama_lengkap"],
                               r["status_tugas"], r["status_pembayaran"], rupiah(r["harga_disepakati"]),
                               rupiah(r["komisi_tercatat"]), r["waktu_mulai"].replace("T", " ")[:16]) for r in shown)
            self.select()
        self.request("GET", "/employee/me" if self.employee else "/penugasan", loaded)

    def finish(self):
        row = self.selected()
        if self.busy or not row or row["status_tugas"] != "Proses":
            return
        if not messagebox.askyesno("Selesaikan pekerjaan", f"Pekerjaan #{row['id_penugasan']} sudah selesai?", parent=self):
            return
        prefix = "/employee" if self.employee else ""
        body = {} if self.employee else {"rating_customer": int(self.rating.get()) if self.rating.get() else None}
        self.request("POST", f"{prefix}/penugasan/{row['id_penugasan']}/selesai", lambda r: self.refresh(), json=body)

    def cancel(self):
        row = self.selected()
        if self.busy or not row or row["status_tugas"] != "Proses":
            return
        if messagebox.askyesno("Batalkan pekerjaan", "Batalkan pekerjaan ini? Nilainya tidak menjadi komisi.", parent=self):
            self.request("POST", f"/penugasan/{row['id_penugasan']}/batal", lambda r: self.refresh())

    def pay(self):
        row = self.selected()
        if self.busy or not row:
            return
        if messagebox.askyesno("Catat pembayaran", f"Pembayaran {rupiah(row['total_tagihan'])} untuk transaksi #{row['id_transaksi']} sudah diterima?", parent=self):
            self.request("POST", f"/transaksi/{row['id_transaksi']}/bayar", lambda r: self.refresh(),
                         json={"metode_pembayaran": self.method.get()})


class EmployeesPage(ApiPage):
    auto_refresh = True

    def __init__(self, parent, api):
        super().__init__(parent, api)
        ttk.Button(self, text="Muat ulang", command=self.refresh).pack(anchor="w", pady=(0, 12))
        self.employees = DataTable(self, (
            ("id", "No.", 45), ("name", "Nama", 100), ("role", "Peran", 80), ("skills", "Skill", 160),
            ("status", "Ketersediaan", 100), ("total", "Akumulasi", 115), ("rating", "Rating", 60), ("contact", "Kontak", 100),
        ), "Belum ada karyawan.")
        self.employees.pack(fill="both", expand=True)

    def refresh(self):
        self.request("GET", "/karyawan", lambda rows: self.employees.set_rows(
            (r["id_karyawan"], r["nama"], r["role"], r["skills"], "Tersedia" if r["status_tersedia"] else "Sibuk",
             rupiah(r["akumulasi_nilai"]), r["rating_rata_rata"], r["kontak"]) for r in rows))


class ReportsPage(ApiPage):
    MONTHS = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember")

    def __init__(self, parent, api):
        super().__init__(parent, api)
        period = ttk.Frame(self, style="Fields.TFrame")
        period.pack(fill="x", pady=(0, 12))
        self.month = ttk.Combobox(period, values=self.MONTHS, width=12, state="readonly")
        self.month.current(date.today().month - 1)
        self.month.pack(side="left")
        self.year = ttk.Spinbox(period, from_=1, to=9998, width=6)
        self.year.set(date.today().year)
        self.year.pack(side="left", padx=8)
        self.show_button = ttk.Button(period, text="Tampilkan", command=self.refresh)
        self.show_button.pack(side="left")
        self.summary = ttk.Label(self, style="Field.TLabel", wraplength=650)
        self.summary.pack(fill="x", pady=(0, 12))
        self.sections = ttk.Notebook(self)
        self.sections.pack(fill="both", expand=True)
        self.finance = DataTable(self.sections, (("service", "Layanan", 150), ("finished", "Selesai", 90),
            ("value", "Nilai pekerjaan selesai", 180)), "Belum ada layanan selesai pada periode ini.")
        self.performance = DataTable(self.sections, (("name", "Karyawan", 120), ("jobs", "Pekerjaan selesai", 130),
            ("rating", "Rating keseluruhan", 130), ("value", "Nilai layanan", 120), ("commission", "Komisi", 110)), "Belum ada karyawan.")
        self.sections.add(self.finance, text="Layanan")
        self.sections.add(self.performance, text="Performa karyawan")

    def refresh(self):
        if self.busy:
            return
        try:
            year, month = int(self.year.get()), self.month.current() + 1
            start, end = date(year, month, 1), date(year, month, monthrange(year, month)[1])
            if year > 9998:
                raise ValueError
        except (ValueError, IndexError):
            self.message.configure(text="Pilih bulan dan tahun yang valid (1-9998).")
            return
        params = {"start": start.isoformat(), "end": end.isoformat()}

        def financial(row):
            self.summary.configure(text=f"{row['jumlah_transaksi']} transaksi lunas | Penerimaan: {rupiah(row['total_pendapatan'])}\n"
                f"Komisi: {rupiah(row['total_komisi'])} | Setelah komisi: {rupiah(row['pendapatan_bersih'])}\n"
                "Penerimaan mengikuti tanggal bayar; tabel mengikuti tanggal pekerjaan selesai.")
            self.request("GET", "/laporan/layanan", services, params=params)

        def services(rows):
            self.finance.set_rows((r["nama_layanan"], r["jumlah"], rupiah(r["total_pendapatan"])) for r in rows)
            self.request("GET", "/laporan/karyawan", employees, params=params)

        def employees(rows):
            self.performance.set_rows((r["nama"], r["jumlah_tugas"], r["rating_rata_rata"], rupiah(r["total_nilai"]),
                                       rupiah(r["total_komisi"])) for r in rows)
        self.request("GET", "/laporan/keuangan", financial, params=params)
