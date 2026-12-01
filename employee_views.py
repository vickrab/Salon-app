"""Employee income ledger and service feedback, scoped by the signed-in session."""
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
import tkinter as tk
from tkinter import ttk, messagebox

from live_views import ScrollArea
from salon_pos.service import SALON_TZ
from views import ApiPage, DataTable, rupiah
from ui_theme import SOFT, INK


def job_time(row):
    value = datetime.fromisoformat(row.get("waktu_selesai") or row["waktu_mulai"])
    return value.replace(tzinfo=SALON_TZ) if value.tzinfo is None else value.astimezone(SALON_TZ)


def stars(value):
    filled = int(Decimal(str(value or 0)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return "\u2605" * filled + "\u2606" * (5-filled)


def feedback_preview(text):
    compact = " ".join(text.split())
    return compact if len(compact) <= 120 else compact[:120].rstrip() + "…"


class IncomePage(ApiPage):
    auto_refresh = True

    def __init__(self,parent,api):
        super().__init__(parent,api)
        self.data = None
        self.entries = []
        self._displayed = None
        wallet = ttk.Frame(self,style="Wallet.TFrame",padding=22)
        wallet.pack(fill="x",pady=(0,14))
        self.summary = ttk.Label(wallet,style="WalletCaption.TLabel")
        self.summary.pack(anchor="w")
        ttk.Label(wallet,text="Total komisi tercatat",style="WalletCaption.TLabel").pack(anchor="w",pady=(10,0))
        self.balance = ttk.Label(wallet,text=rupiah(0),style="WalletAmount.TLabel")
        self.balance.pack(anchor="w",pady=5)
        self.breakdown = ttk.Label(wallet,style="WalletCaption.TLabel",wraplength=650)
        self.breakdown.pack(anchor="w")
        ttk.Label(wallet,text="Akumulasi komisi pekerjaan selesai; belum menunjukkan transfer ke rekening.",
                  style="WalletCaption.TLabel",wraplength=650).pack(anchor="w",pady=(10,0))
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x")
        ttk.Label(toolbar,text="Riwayat aktivitas",style="CardTitle.TLabel").pack(side="left")
        self.period = ttk.Combobox(toolbar,values=("Semua waktu","Hari ini","7 hari terakhir","30 hari terakhir"),state="readonly",width=20)
        self.period.current(0)
        self.period.pack(side="right",padx=(8,0))
        self.period.bind("<<ComboboxSelected>>",lambda e:self.render())
        ttk.Button(toolbar,text="Muat ulang",command=self.refresh).pack(side="right")
        self.metrics = ttk.Label(self,style="Muted.TLabel",wraplength=650)
        self.metrics.pack(anchor="w",pady=(8,6))
        self.updated = ttk.Label(self,style="Muted.TLabel")
        self.updated.pack(side="bottom",anchor="w",pady=(6,0))
        self.ledger = ScrollArea(self)
        self.ledger.pack(fill="both",expand=True)

    def refresh(self):
        def loaded(data):
            self.data = data
            self.summary.configure(text=data["karyawan"]["nama"] + " | Income")
            self.balance.configure(text=rupiah(data["total_komisi"]))
            pending = Decimal(str(data["total_komisi"]))-Decimal(str(data["komisi_transaksi_lunas"]))
            self.breakdown.configure(text=f"Transaksi lunas: {rupiah(data['komisi_transaksi_lunas'])}   |   Belum lunas: {rupiah(pending)}")
            self.updated.configure(text="Diperbarui " + datetime.now(SALON_TZ).strftime("%H:%M:%S") + " WIB | Otomatis setiap 5 detik")
            self.render()
        self.request("GET","/employee/me",loaded)

    def render(self):
        if self.data is None:
            return
        today = datetime.now(SALON_TZ).date()
        days = {1:1,2:7,3:30}.get(self.period.current())
        rows = sorted(self.data["pekerjaan"],key=lambda r:(job_time(r),r["id_penugasan"]),reverse=True)
        self.entries = [r for r in rows if days is None or today-timedelta(days=days-1) <= job_time(r).date() <= today]
        completed = [r for r in self.entries if r["status_tugas"] == "Selesai"]
        total = sum((Decimal(str(r["komisi_tercatat"])) for r in completed),Decimal(0))
        self.metrics.configure(text=f"Periode ini: {len(completed)} layanan selesai | Komisi {rupiah(total)} | {len(self.entries)} aktivitas")
        if self.entries == self._displayed:
            return
        self._displayed = self.entries
        position = self.ledger.canvas.yview()[0]
        for child in self.ledger.body.winfo_children():
            child.destroy()
        day = None
        if not self.entries:
            ttk.Label(self.ledger.body,text="Belum ada aktivitas pada periode ini.",padding=20).pack(anchor="w")
        for row in self.entries:
            timestamp = job_time(row)
            if day != timestamp.date():
                day = timestamp.date()
                ttk.Label(self.ledger.body,text=day.strftime("%d-%m-%Y"),style="CardTitle.TLabel",padding=(8,12)).pack(anchor="w")
            card = ttk.Frame(self.ledger.body,style="Card.TFrame",padding=(16,12))
            card.pack(fill="x",pady=(0,7))
            finished = row["status_tugas"] == "Selesai"
            amount = "+ " + rupiah(row["komisi_tercatat"]) if finished else "Belum ada komisi"
            ttk.Label(card,text=amount,style="IncomeCredit.TLabel").pack(side="right",padx=(10,0))
            ttk.Label(card,text=row["nama_layanan"],style="CardTitle.TLabel",wraplength=340).pack(anchor="w")
            ttk.Label(card,text=f"{row['nama_lengkap']} | {timestamp:%H:%M} WIB | #{row['id_penugasan']}",
                      style="Muted.TLabel",wraplength=340).pack(anchor="w",pady=4)
            ttk.Label(card,text=f"Harga {rupiah(row['harga_disepakati'])} | {row['status_tugas']} | {row['status_pembayaran']}",
                      style="Muted.TLabel",wraplength=340).pack(anchor="w")
        self.ledger.update_idletasks()
        self.ledger.canvas.yview_moveto(position)


class FeedbackPage(ApiPage):
    auto_refresh = True

    def __init__(self,parent,api):
        super().__init__(parent,api)
        self.rows = {}
        header = ttk.Frame(self)
        header.pack(fill="x")
        self.summary = ttk.Label(header,style="CardTitle.TLabel")
        self.summary.pack(side="left")
        ttk.Button(header,text="Muat ulang",command=self.refresh).pack(side="right")
        rating = ttk.Frame(self)
        rating.pack(fill="x",pady=(8,14))
        self.stars = ttk.Label(rating,text=stars(None),style="RatingStars.TLabel")
        self.stars.pack(side="left")
        self.score = ttk.Label(rating,text="Belum ada rating",style="Muted.TLabel",wraplength=350)
        self.score.pack(side="left",padx=(16,0))
        self.updated = ttk.Label(self,style="Muted.TLabel")
        self.updated.pack(side="bottom",anchor="w",pady=(8,0))
        detail_frame = ttk.Frame(self)
        detail_frame.pack(side="bottom",fill="x",pady=(10,0))
        detail_header = ttk.Frame(detail_frame)
        detail_header.pack(fill="x",pady=(0,6))
        ttk.Label(detail_header,text="Feedback terpilih",style="CardTitle.TLabel").pack(side="left")
        self.expand_button = ttk.Button(detail_header,text="Lihat lengkap",command=self.expand,state="disabled")
        self.expand_button.pack(side="right")
        self.detail = tk.Text(detail_frame,height=2,wrap="word",font=("Segoe UI",11),state="disabled",background=SOFT,foreground=INK,relief="flat",padx=10,pady=8)
        detail_scroll = ttk.Scrollbar(detail_frame,orient="vertical",command=self.detail.yview)
        detail_scroll.pack(side="right",fill="y")
        self.detail.pack(fill="x",expand=True)
        self.detail.configure(yscrollcommand=detail_scroll.set)
        self.table = DataTable(self,(("id","ID",45),("feedback","Feedback",230),("service","Layanan",130),
            ("price","Harga layanan",120),("rating","Rating",110),("date","Tanggal layanan",155)),"Belum ada layanan selesai.")
        self.table.pack(fill="both",expand=True)
        self.table.tree.bind("<<TreeviewSelect>>",lambda e:self.select())
        self.select()

    def refresh(self):
        def loaded(data):
            jobs = sorted((r for r in data["pekerjaan"] if r["status_tugas"] == "Selesai"),
                          key=lambda r:(job_time(r),r["id_penugasan"]),reverse=True)
            ratings = [Decimal(str(r["rating_customer"])) for r in jobs if r["rating_customer"] is not None]
            average = (sum(ratings)/len(ratings)).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP) if ratings else None
            self.summary.configure(text=data["karyawan"]["nama"] + " | Feedback layanan")
            self.stars.configure(text=stars(average))
            self.score.configure(text=f"{average} / 5 dari {len(ratings)} penilaian | {len(jobs)} layanan selesai" if ratings else "Belum ada rating | " + str(len(jobs)) + " layanan selesai")
            rows = {r["id_penugasan"]:r for r in jobs}
            if rows != self.rows:
                self.rows = rows
                self.table.set_rows((r["id_penugasan"],feedback_preview(r.get("feedback") or "Belum ada feedback"),r["nama_layanan"],
                    rupiah(r["harga_disepakati"]),stars(r["rating_customer"]) if r["rating_customer"] is not None else "Belum dinilai",
                    job_time(r).strftime("%d-%m-%Y %H:%M")) for r in jobs)
                self.select()
            self.updated.configure(text="Diperbarui " + datetime.now(SALON_TZ).strftime("%H:%M:%S") + " WIB | Otomatis setiap 5 detik")
        self.request("GET","/employee/me",loaded)

    def select(self):
        selection = self.table.tree.selection()
        row = self.rows.get(int(self.table.tree.item(selection[0],"values")[0])) if selection else None
        self.selected_row = row
        text = (row.get("feedback") or "Customer belum memberikan feedback.") if row else "Pilih baris untuk membaca feedback."
        self.expand_button.state(["!disabled" if row and len(text) > 120 else "disabled"])
        self.detail.configure(state="normal")
        self.detail.delete("1.0","end")
        self.detail.insert("1.0",feedback_preview(text))
        self.detail.configure(state="disabled")

    def expand(self):
        row = self.selected_row
        if not row or not row.get("feedback"):
            return
        dialog = tk.Toplevel(self)
        dialog.title("Feedback lengkap")
        dialog.geometry("640x440")
        dialog.minsize(420,300)
        dialog.transient(self.winfo_toplevel())
        body = ttk.Frame(dialog,padding=24)
        body.pack(fill="both",expand=True)
        ttk.Label(body,text=row["nama_layanan"],style="CardTitle.TLabel",wraplength=550).pack(anchor="w")
        ttk.Label(body,text=job_time(row).strftime("%d-%m-%Y %H:%M WIB"),style="Muted.TLabel").pack(anchor="w",pady=(6,14))
        close = ttk.Button(body,text="Tutup",command=dialog.destroy)
        close.pack(side="bottom",anchor="e",pady=(14,0))
        content = tk.Text(body,wrap="word",font=("Segoe UI",11),padx=12,pady=12,
                          spacing1=3,spacing3=6,relief="flat",background=SOFT,foreground=INK)
        scroll = ttk.Scrollbar(body,command=content.yview)
        scroll.pack(side="right",fill="y")
        content.pack(fill="both",expand=True)
        content.configure(yscrollcommand=scroll.set)
        content.insert("1.0",row["feedback"])
        content.configure(state="disabled")
        dialog.bind("<Escape>",lambda e:dialog.destroy())
        close.focus_set()
        return dialog


class ShiftPage(ApiPage):
    auto_refresh = True

    def __init__(self,parent,api):
        super().__init__(parent,api)
        ttk.Label(self,text="Rencanakan hari liburmu",style="CardTitle.TLabel").pack(anchor="w")
        self.rules = ttk.Label(self,style="Muted.TLabel",wraplength=650)
        self.rules.pack(anchor="w",pady=(8,18))
        form = ttk.Frame(self)
        form.pack(fill="x",pady=(0,12))
        ttk.Label(form,text="Tanggal libur (YYYY-MM-DD)",style="Field.TLabel").pack(anchor="w")
        inputs = ttk.Frame(form)
        inputs.pack(fill="x",pady=8)
        self.day = ttk.Entry(inputs,width=16)
        self.day.insert(0,(datetime.now(SALON_TZ).date()+timedelta(days=7)).isoformat())
        self.day.pack(side="left",padx=(0,8))
        self.day.bind("<Return>",lambda e:self.submit())
        ttk.Button(inputs,text="Ajukan libur",style="Primary.TButton",command=self.submit).pack(side="left")
        ttk.Button(inputs,text="Muat ulang",command=self.refresh).pack(side="right")
        self.notice = ttk.Label(self,style="Muted.TLabel",wraplength=650)
        self.notice.pack(anchor="w",pady=(0,14))
        ttk.Label(self,text="Jadwal libur saya",style="CardTitle.TLabel").pack(anchor="w",pady=(0,8))
        self.table = DataTable(self,(("date","Tanggal libur",180),("status","Status",170),
                                    ("requested","Diajukan pada",200)),"Belum ada pengajuan libur.")
        self.table.pack(fill="both",expand=True)

    def refresh(self):
        def loaded(data):
            self.rules.configure(text=f"Ajukan minimal 7 hari sebelumnya. Maksimal {data['kuota']} karyawan libur per hari.\nTanggal paling awal: {data['tanggal_minimal']}.")
            today = datetime.now(SALON_TZ).date().isoformat()
            self.table.set_rows((r["tanggal"],"Terjadwal" if r["tanggal"] > today else "Hari ini" if r["tanggal"] == today else "Selesai",
                datetime.fromisoformat(r["diajukan_pada"]).strftime("%d-%m-%Y %H:%M")) for r in data["libur"])
        self.request("GET","/employee/leave",loaded)

    def submit(self):
        if self.busy:
            return
        try:
            selected = date.fromisoformat(self.day.get().strip())
        except ValueError:
            messagebox.showwarning("Periksa tanggal","Isi tanggal dengan format YYYY-MM-DD, contoh 2026-12-15.",parent=self)
            return
        def saved(row):
            self.notice.configure(text=f"Libur tanggal {row['tanggal']} berhasil dicatat.")
            self.refresh()
        self.request("POST","/employee/leave",saved,json={"tanggal":selected.isoformat()},
                     on_error=lambda message:messagebox.showwarning("Pengajuan libur belum berhasil",message,parent=self))
