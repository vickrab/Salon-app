from datetime import datetime, timedelta
from tkinter import messagebox, ttk

from salon_pos.service import SALON_TZ
from views import ApiPage, DataTable


class BookingPage(ApiPage):
    def __init__(self, parent, api, on_booked=None):
        super().__init__(parent, api)
        self.on_booked = on_booked
        ttk.Label(self, text="Booking kunjungan salon", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(self, text="Pilih layanan dan waktu kunjungan. Harga akhir ditentukan salon.\n"
                  "Booking menunggu pemeriksaan salon, belum menjamin slot tersedia.",
                  style="Field.TLabel", wraplength=580).pack(anchor="w", pady=(6, 12))
        form = ttk.Frame(self, style="Fields.TFrame")
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)
        self.name = ttk.Entry(form)
        self.phone = ttk.Entry(form)
        self.service = ttk.Combobox(form, state="readonly")
        self.arrival = ttk.Combobox(form, values=("Booking", "Walk-in"), state="readonly")
        self.arrival.set("Booking")
        self.arrival.bind("<<ComboboxSelected>>", self.change_arrival)
        self.date = ttk.Entry(form)
        self.time = ttk.Entry(form)
        self.notes = ttk.Entry(form)
        self.date.insert(0, (datetime.now(SALON_TZ) + timedelta(days=1)).strftime("%Y-%m-%d"))
        for row, (label, widget) in enumerate((
            ("Nama lengkap", self.name), ("Nomor HP", self.phone),
            ("Layanan / harga dasar", self.service), ("Kedatangan", self.arrival), ("Tanggal (YYYY-MM-DD)", self.date),
            ("Jam (HH:MM, UTC+07:00)", self.time), ("Catatan (opsional)", self.notes),
        )):
            ttk.Label(form, text=label, style="Field.TLabel").grid(row=row, column=0, sticky="w", padx=(0, 12), pady=8)
            widget.grid(row=row, column=1, sticky="ew", pady=8)
        actions = ttk.Frame(self, style="Fields.TFrame")
        actions.pack(fill="x", pady=(16, 0))
        self.submit_button = ttk.Button(actions, text="Kirim booking", command=self.submit, state="disabled")
        self.submit_button.pack(side="left")
        ttk.Button(actions, text="Muat layanan", command=self.refresh).pack(side="left", padx=8)
        self.services = []

    def change_arrival(self, event=None):
        state = "disabled" if self.arrival.get() == "Walk-in" else "normal"
        self.date.configure(state=state)
        self.time.configure(state=state)

    def refresh(self):
        def loaded(rows):
            self.services = rows
            self.service.configure(values=[f"{r['nama_layanan']} - Rp {r['harga_dasar']:,.0f}"
                                           for r in rows])
            if rows:
                self.service.current(0)
                self.submit_button.state(["!disabled"])
            else:
                self.service.set("")
                self.submit_button.state(["disabled"])
                self.message.configure(text="Belum ada layanan. Hubungi salon.")
        self.request("GET", "/layanan", loaded)

    def submit(self):
        if self.busy:
            return
        selected = self.service.current()
        if selected < 0:
            self.message.configure(text="Pilih layanan terlebih dahulu.")
            return
        when = None
        if self.arrival.get() == "Booking":
            try:
                when = datetime.strptime(f"{self.date.get().strip()} {self.time.get().strip()}", "%Y-%m-%d %H:%M").replace(tzinfo=SALON_TZ).isoformat()
            except ValueError:
                self.message.configure(text="Gunakan tanggal YYYY-MM-DD dan jam HH:MM yang valid.")
                return
        body = dict(nama_lengkap=self.name.get(), no_hp=self.phone.get(),
                    id_layanan=self.services[selected]["id_layanan"],
                    waktu_booking=when, tipe_kedatangan=self.arrival.get(), catatan_request=self.notes.get())

        def submitted(row):
            self.time.delete(0, "end")
            self.notes.delete(0, "end")
            self.message.configure(text=f"Booking #{row['id_reservasi']} diterima — {row['status_antrean']}. "
                                   "Simpan nomor booking dan hubungi salon untuk konfirmasi jadwal.")
            if self.on_booked:
                self.on_booked(row)
        self.request("POST", "/bookings", submitted, json=body)


class BookingQueuePage(ApiPage):
    auto_refresh = True

    def __init__(self, parent, api, on_assign=None):
        super().__init__(parent, api)
        self.on_assign = on_assign
        ttk.Label(self, text="Antrean kunjungan", style="CardTitle.TLabel").pack(anchor="w")
        actions = ttk.Frame(self, style="Fields.TFrame")
        actions.pack(fill="x", pady=12)
        self.status = ttk.Combobox(actions, values=("Semua", "Menunggu", "Diproses", "Selesai", "Batal"),
                                   state="readonly", width=14)
        self.status.set("Menunggu")
        self.status.pack(side="left")
        self.status.bind("<<ComboboxSelected>>", lambda event: self.refresh())
        ttk.Button(actions, text="Muat ulang", command=self.refresh).pack(side="left", padx=8)
        self.cancel_button = ttk.Button(actions, text="Batalkan booking", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="left")
        self.assign_button = ttk.Button(actions, text="Proses booking", command=self.assign, state="disabled")
        self.assign_button.pack(side="left", padx=8)
        self.table = DataTable(self, (
            ("id", "No.", 45), ("when", "Waktu (UTC+07)", 140), ("name", "Customer", 110),
            ("phone", "Nomor HP", 120), ("service", "Layanan", 110),
            ("type", "Kedatangan", 85), ("status", "Status", 85),
        ), "Belum ada antrean untuk status ini.")
        self.table.pack(fill="both", expand=True)
        self.detail = ttk.Label(self, style="Field.TLabel", wraplength=580)
        self.detail.pack(fill="x", pady=(10, 0))
        self.rows = {}
        self.table.tree.bind("<<TreeviewSelect>>", self.select)

    def selected(self):
        selection = self.table.tree.selection()
        if selection:
            return self.rows.get(int(self.table.tree.item(selection[0], "values")[0]))

    def select(self, event=None):
        row = self.selected()
        self.cancel_button.state(["!disabled" if row and row["status_antrean"] == "Menunggu" else "disabled"])
        self.assign_button.state(["!disabled" if self.on_assign and row and row["status_antrean"] == "Menunggu" else "disabled"])
        self.detail.configure(text=f"Catatan: {row.get('catatan_request') or '-'}" if row else "")

    def refresh(self):
        params = {} if self.status.get() == "Semua" else {"status": self.status.get()}

        def loaded(rows):
            self.rows = {r["id_reservasi"]: r for r in rows}
            self.table.set_rows((r["id_reservasi"], datetime.fromisoformat(r["waktu_booking"]).strftime("%d-%m-%Y %H:%M"),
                                 r["nama_lengkap"], r["no_hp"], r.get("nama_layanan") or "Belum dipilih",
                                 r["tipe_kedatangan"], r["status_antrean"]) for r in rows)
            self.select()
        self.request("GET", "/reservasi", loaded, params=params)

    def cancel(self):
        row = self.selected()
        if self.busy or not row or row["status_antrean"] != "Menunggu":
            return
        if messagebox.askyesno("Batalkan booking", f"Batalkan booking #{row['id_reservasi']}?", parent=self):
            self.request("POST", f"/reservasi/{row['id_reservasi']}/batal", lambda result: self.refresh())

    def assign(self):
        row = self.selected()
        if not self.busy and row and row["status_antrean"] == "Menunggu" and self.on_assign:
            self.on_assign(row)


class BookingStatusPage(ApiPage):
    auto_refresh = True

    def __init__(self, parent, api):
        super().__init__(parent, api)
        ttk.Label(self, text="Status kunjungan saya", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(self, text="Simpan nomor dan kode akses. Kode ini diperlukan setelah aplikasi ditutup; jangan dibagikan.",
                  style="Field.TLabel", wraplength=650).pack(fill="x", pady=10)
        ttk.Label(self, text="Nomor booking", style="Field.TLabel").pack(anchor="w")
        self.booking_id = ttk.Entry(self)
        self.booking_id.pack(fill="x", pady=(4, 8))
        ttk.Label(self, text="Kode akses rahasia", style="Field.TLabel").pack(anchor="w")
        self.token = ttk.Entry(self)
        self.token.pack(fill="x", pady=(4, 8))
        ttk.Button(self, text="Periksa status", command=self.refresh).pack(anchor="w")
        self.summary = ttk.Label(self, style="Field.TLabel", wraplength=650)
        self.summary.pack(fill="x", pady=12)
        rating_bar = ttk.Frame(self, style="Fields.TFrame")
        rating_bar.pack(side="bottom", fill="x", pady=(10, 0))
        ttk.Label(rating_bar, text="Rating pekerjaan terpilih", style="Field.TLabel").pack(side="left")
        self.rating = ttk.Combobox(rating_bar, values=(1, 2, 3, 4, 5), state="readonly", width=4)
        self.rating.pack(side="left", padx=8)
        ttk.Button(rating_bar, text="Kirim rating", command=self.rate).pack(side="left")
        self.jobs = DataTable(self, (("id", "No.", 45), ("service", "Layanan", 120), ("employee", "Karyawan", 110),
            ("status", "Pekerjaan", 100), ("price", "Harga disepakati", 130), ("payment", "Pembayaran", 100),
            ("rating", "Rating", 60)), "Belum ada penugasan.")
        self.jobs.pack(fill="both", expand=True)

    def remember(self, row):
        self.booking_id.delete(0, "end")
        self.booking_id.insert(0, row["id_reservasi"])
        self.token.delete(0, "end")
        self.token.insert(0, row["booking_token"])

    def refresh(self):
        if not self.booking_id.get() or not self.token.get():
            return
        try:
            booking_id = int(self.booking_id.get())
            if booking_id <= 0:
                raise ValueError
        except ValueError:
            self.message.configure(text="Nomor booking harus berupa angka positif.")
            return

        def loaded(row):
            from views import rupiah
            self.summary.configure(text=f"Booking #{row['id_reservasi']} - {row['layanan']}\n"
                f"{row['waktu_booking'][:16].replace('T', ' ')} UTC+07:00 | Antrean: {row['status_antrean']}")
            self.jobs.set_rows((j["id_penugasan"], j["nama_layanan"], j["nama_karyawan"], j["status_tugas"],
                               rupiah(j["harga_disepakati"]), j["status_pembayaran"], j["rating_customer"] or "-") for j in row["pekerjaan"])
        self.request("GET", f"/bookings/{booking_id}", loaded, headers={"X-Booking-Token": self.token.get().strip()})

    def rate(self):
        selected = self.jobs.tree.selection()
        if not selected or not self.rating.get():
            self.message.configure(text="Pilih pekerjaan selesai dan rating 1-5.")
            return
        job_id = int(self.jobs.tree.item(selected[0], "values")[0])
        self.request("POST", f"/bookings/{self.booking_id.get()}/rating", lambda r: self.refresh(),
                     json={"id_penugasan": job_id, "rating_customer": int(self.rating.get())},
                     headers={"X-Booking-Token": self.token.get().strip()})


class AssignmentForm(ApiPage):
    def __init__(self, parent, api, on_assigned):
        super().__init__(parent, api)
        self.booking = None
        self.on_assigned = on_assigned
        self.services, self.managers, self.candidates = [], [], []
        self.customer = ttk.Label(self, text="Pilih antrean lalu klik Proses booking.", style="Field.TLabel", wraplength=650)
        self.customer.pack(fill="x", pady=(0, 12))
        form = ttk.Frame(self, style="Fields.TFrame")
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)
        self.manager = ttk.Combobox(form, state="readonly")
        self.service = ttk.Combobox(form, state="readonly")
        self.price = ttk.Entry(form)
        self.employee = ttk.Combobox(form, state="readonly")
        self.service.bind("<<ComboboxSelected>>", lambda e: self.choose_service())
        for i, (label, field) in enumerate((("Owner / manager", self.manager), ("Layanan", self.service),
                                           ("Harga disepakati (Rp)", self.price), ("Karyawan", self.employee))):
            ttk.Label(form, text=label, style="Field.TLabel").grid(row=i, column=0, sticky="w", padx=(0, 12), pady=8)
            field.grid(row=i, column=1, sticky="ew", pady=8)
        self.search_button = ttk.Button(self, text="Cari karyawan", command=self.recommend, state="disabled")
        self.search_button.pack(anchor="w", pady=10)
        self.reason = ttk.Label(self, style="Field.TLabel", wraplength=650)
        self.reason.pack(fill="x", pady=(0, 10))
        self.submit_button = ttk.Button(self, text="Konfirmasi penugasan", command=self.submit, state="disabled")
        self.submit_button.pack(anchor="w")

    def set_booking(self, row):
        self.booking = row
        self.customer.configure(text=f"Antrean #{row['id_reservasi']} - {row['nama_lengkap']} ({row['tipe_kedatangan']})\n"
                                f"Catatan: {row.get('catatan_request') or '-'}")
        self.submit_button.state(["disabled"])

    def refresh(self):
        if not self.booking:
            return

        def managers(rows):
            self.managers = [r for r in rows if r["role"] == "Manager"]
            self.manager.configure(values=[r["nama"] for r in self.managers])
            if self.managers:
                self.manager.current(0)
            self.request("GET", "/layanan", services)

        def services(rows):
            self.services = [r for r in rows if not self.booking.get("id_layanan") or r["id_layanan"] == self.booking["id_layanan"]]
            self.service.configure(values=[r["nama_layanan"] for r in self.services])
            if self.services:
                self.service.current(0)
                self.choose_service()
            else:
                self.search_button.state(["disabled"])
                self.message.configure(text="Layanan tidak tersedia.")
        self.request("GET", "/karyawan", managers)

    def choose_service(self):
        self.price.delete(0, "end")
        self.price.insert(0, self.services[self.service.current()]["harga_dasar"])
        self.candidates = []
        self.employee.set("")
        self.employee.configure(values=[])
        self.reason.configure(text="")
        self.submit_button.state(["disabled"])
        self.search_button.state(["!disabled"])

    def recommend(self):
        if self.service.current() < 0:
            return
        service = self.services[self.service.current()]

        def loaded(row):
            self.candidates = ([row["rekomendasi"]] + row["alternatif"]) if row["rekomendasi"] else []
            self.employee.configure(values=["Otomatis sesuai giliran"] + [r["nama"] for r in self.candidates])
            self.employee.current(0)
            self.reason.configure(text=(f"Rekomendasi: {self.candidates[0]['nama']} - {self.candidates[0]['alasan']}"
                                        if self.candidates else "Tidak ada karyawan tersedia dengan skill yang sesuai."))
            self.submit_button.state(["!disabled" if self.candidates and self.managers else "disabled"])
        self.request("GET", f"/layanan/{service['id_layanan']}/rekomendasi", loaded)

    def submit(self):
        if self.busy or not self.booking or self.manager.current() < 0 or self.service.current() < 0:
            return
        body = dict(id_manager=self.managers[self.manager.current()]["id_karyawan"], harga_disepakati=self.price.get().strip(),
                    id_layanan=self.services[self.service.current()]["id_layanan"])
        if self.employee.current() > 0:
            body["id_karyawan"] = self.candidates[self.employee.current() - 1]["id_karyawan"]

        def assigned(row):
            self.booking = None
            self.submit_button.state(["disabled"])
            self.customer.configure(text=f"Penugasan #{row['id_penugasan']} tersimpan. Pilih antrean berikutnya.")
            self.on_assigned()
        self.request("POST", f"/reservasi/{self.booking['id_reservasi']}/assign", assigned, json=body)
