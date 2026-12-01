from datetime import datetime, timedelta
from tkinter import ttk

from salon_pos.service import SALON_TZ
from views import ApiPage, DataTable


class BookingPage(ApiPage):
    def __init__(self, parent, api, on_booked=None, *, onsite=False):
        super().__init__(parent, api)
        self.on_booked = on_booked
        self.onsite = onsite
        ttk.Label(self, text="Catat customer datang" if onsite else "Booking kunjungan salon", style="CardTitle.TLabel").pack(anchor="w")
        caption = ("Isi nama dan nomor telepon. Layanan dipilih saat antrean diproses; customer tidak memerlukan akun." if onsite else
                   "Pilih layanan dan waktu kunjungan. Harga akhir ditentukan salon.\n"
                   "Booking menunggu pemeriksaan salon, belum menjamin slot tersedia.")
        ttk.Label(self, text=caption,
                  style="Muted.TLabel", wraplength=620).pack(anchor="w", pady=(6, 12))
        form = ttk.Frame(self, style="Fields.TFrame")
        form.pack(fill="x")
        form.columnconfigure((0, 1), weight=1, uniform="booking")
        self.name = ttk.Entry(form)
        self.phone = ttk.Entry(form)
        self.service = ttk.Combobox(form, state="readonly")
        self.arrival = ttk.Combobox(form, values=("Booking", "Walk-in"), state="readonly")
        self.arrival.set("Walk-in" if onsite else "Booking")
        self.arrival.bind("<<ComboboxSelected>>", self.change_arrival)
        self.date = ttk.Entry(form)
        self.time = ttk.Entry(form)
        self.notes = ttk.Entry(form)
        self.date.insert(0, (datetime.now(SALON_TZ) + timedelta(days=1)).strftime("%Y-%m-%d"))
        fields = (
            ("Nama lengkap", self.name), ("Nomor HP", self.phone),
            ("Layanan / harga dasar", self.service), ("Kedatangan", self.arrival), ("Tanggal (YYYY-MM-DD)", self.date),
            ("Jam (HH:MM, UTC+07:00)", self.time), ("Catatan (opsional)", self.notes),
        )
        if onsite:
            fields = tuple((label, widget) for label, widget in fields if widget not in (self.arrival, self.date, self.time, self.service))
        for index, (label, widget) in enumerate(fields):
            row, column = divmod(index, 2)
            span = 2 if widget is self.notes else 1
            if span == 2:
                row, column = (index + 1) // 2, 0
            gap = (0, 0) if span == 2 else (0, 12) if column == 0 else (12, 0)
            ttk.Label(form, text=label, style="Field.TLabel").grid(
                row=row * 2, column=column, columnspan=span, sticky="w", padx=gap, pady=(12, 5))
            widget.grid(row=row * 2 + 1, column=column, columnspan=span, sticky="ew", padx=gap)
        actions = ttk.Frame(self, style="Fields.TFrame")
        actions.pack(fill="x", pady=(16, 0))
        self.submit_button = ttk.Button(actions, text="Simpan customer datang" if onsite else "Kirim booking", style="Primary.TButton", command=self.submit, state="disabled")
        self.submit_button.pack(side="right")
        ttk.Button(actions, text="Muat layanan", command=self.refresh).pack(side="right", padx=12)
        self.services = []

    def change_arrival(self, event=None):
        state = "disabled" if self.arrival.get() == "Walk-in" else "normal"
        self.date.configure(state=state)
        self.time.configure(state=state)

    def refresh(self):
        if self.onsite:
            self.submit_button.state(["!disabled"])
            return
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
        def submitted(row):
            self.time.delete(0, "end")
            self.notes.delete(0, "end")
            if self.onsite:
                self.name.delete(0, "end")
                self.phone.delete(0, "end")
                self.message.configure(text=f"Customer tersimpan pada antrean #{row['id_reservasi']}.")
            else:
                self.message.configure(text=f"Booking #{row['id_reservasi']} diterima - {row['status_antrean']}. "
                                       "Simpan nomor booking dan hubungi salon untuk konfirmasi jadwal.")
            if self.on_booked:
                self.on_booked(row)
        body = dict(nama_lengkap=self.name.get(), no_hp=self.phone.get(), catatan_request=self.notes.get())
        if self.onsite:
            self.request("POST", "/arrivals", submitted, json=body)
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
        body.update(id_layanan=self.services[selected]["id_layanan"], waktu_booking=when,
                    tipe_kedatangan=self.arrival.get())
        self.request("POST", "/bookings", submitted, json=body)


class BookingStatusPage(ApiPage):
    auto_refresh = True

    def __init__(self, parent, api):
        super().__init__(parent, api)
        ttk.Label(self, text="Status kunjungan saya", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(self, text="Simpan nomor dan kode akses. Kode ini diperlukan setelah aplikasi ditutup; jangan dibagikan.",
                  style="Muted.TLabel", wraplength=620).pack(fill="x", pady=(8, 16))
        lookup = ttk.Frame(self, style="Fields.TFrame")
        lookup.pack(fill="x")
        lookup.columnconfigure(1, weight=1)
        ttk.Label(lookup, text="Nomor booking", style="Field.TLabel").grid(row=0, column=0, sticky="w")
        self.booking_id = ttk.Entry(lookup, width=12)
        self.booking_id.grid(row=1, column=0, sticky="ew", padx=(0, 12), pady=(5, 0))
        ttk.Label(lookup, text="Kode akses rahasia", style="Field.TLabel").grid(row=0, column=1, sticky="w")
        self.token = ttk.Entry(lookup)
        self.token.grid(row=1, column=1, sticky="ew", padx=(0, 12), pady=(5, 0))
        ttk.Button(lookup, text="Periksa status", style="Primary.TButton", command=self.refresh).grid(row=1, column=2, sticky="s")
        self.summary = ttk.Label(self, style="Summary.TLabel", wraplength=620)
        self.summary.pack(fill="x", pady=12)
        rating_bar = ttk.Frame(self, style="Fields.TFrame")
        rating_bar.pack(side="bottom", fill="x", pady=(10, 0))
        ttk.Label(rating_bar, text="Rating pekerjaan terpilih", style="Field.TLabel").pack(side="left")
        self.rating = ttk.Combobox(rating_bar, values=(1, 2, 3, 4, 5), state="readonly", width=4)
        self.rating.pack(side="left", padx=8)
        ttk.Button(rating_bar, text="Kirim rating", style="Primary.TButton", command=self.rate).pack(side="left")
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
