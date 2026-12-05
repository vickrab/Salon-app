"""Owner/manager workflows, using the same asynchronous API widgets as login."""
from datetime import date, timedelta
from decimal import Decimal
import tkinter as tk
from tkinter import ttk, font, messagebox

from views import ApiPage, DataTable, EmployeeAccountsPage, rupiah
from ui_theme import BACKGROUND, INK, ACCENT, MUTED, SOFT, BORDER
from history_views import ReasonDialog, HistoryEditDialog


class ScrollArea(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, background=BACKGROUND)
        bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.configure(yscrollcommand=bar.set)
        self.body = ttk.Frame(self.canvas)
        window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(window, width=e.width))
        self._wheel_root = self.winfo_toplevel()
        self._wheel_binding = self._wheel_root.bind("<MouseWheel>",self.wheel,add="+")

    def wheel(self,event):
        widget = event.widget
        while widget is not None:
            if isinstance(widget,ScrollArea):
                if widget is self:
                    self.canvas.yview_scroll(-int(event.delta/120),"units")
                    return "break"
                return
            widget = getattr(widget,"master",None)

    def destroy(self):
        self._wheel_root.unbind("<MouseWheel>",self._wheel_binding)
        super().destroy()


class LivePage(ApiPage):
    auto_refresh = True

    def __init__(self, parent, api):
        super().__init__(parent, api)
        self.services = []
        self.preview = None
        self.preview_price = None
        self.confirmed_input = None
        self.ongoing_rows = []
        self.payment_dialog = None
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self.registration = ScrollArea(self.tabs)
        self.registration.body.configure(padding=12)
        self.ongoing = ScrollArea(self.tabs)
        self.tabs.add(self.registration, text="Registrasi")
        self.tabs.add(self.ongoing, text="Kunjungan berjalan")
        self.tabs.bind("<<NotebookTabChanged>>", lambda e: self.refresh())
        ttk.Label(self.registration.body, text="Sambut pelangganmu", style="LoginTitle.TLabel").pack(anchor="w", pady=(0, 4))
        ttk.Label(self.registration.body,text="Isi data pelanggan dan pilih layanan. Kami bantu mencari staf yang tersedia.",
                  style="Muted.TLabel",wraplength=660).pack(anchor="w",pady=(0,4))
        fields = ttk.Frame(self.registration.body)
        fields.pack(fill="x")
        fields.columnconfigure((0,1),weight=1,uniform="customer")
        self.name = ttk.Entry(fields)
        self.phone = ttk.Entry(fields)
        self.email = ttk.Entry(fields)
        self.service = ttk.Combobox(fields, state="readonly")
        self.source_frame = ttk.Frame(self.registration.body)
        self.source = ttk.Label(self.source_frame,text="Memuat layanan dari server...",style="Muted.TLabel",wraplength=490,font=("Segoe UI",10))
        for index,(label,field) in enumerate((("Nama customer",self.name),("Nomor telepon (opsional)",self.phone),
                                           ("Email (opsional)",self.email),("Layanan & harga",self.service))):
            row,column = divmod(index,2)
            ttk.Label(fields,text=label).grid(row=row*2,column=column,sticky="w",padx=6,pady=(8,4))
            field.grid(row=row*2+1,column=column,sticky="ew",padx=6)
        self.source_frame.pack(fill="x",pady=(8,0))
        self.source.pack(side="left",fill="x",expand=True)
        ttk.Button(self.source_frame,text="Muat layanan",command=self.refresh).pack(side="right",padx=(8,0))
        self.recommendation = ttk.Label(self.registration.body, text="02 / Pilih layanan, lalu cari staf yang tersedia.", style="Summary.TLabel", wraplength=600)
        self.recommendation.pack(fill="x", pady=12)
        actions = ttk.Frame(self.registration.body)
        actions.pack(fill="x")
        self.confirm_button = ttk.Button(actions,text="Cari staf",style="Primary.TButton",command=self.confirm)
        self.confirm_button.pack(side="left")
        self.cancel_button = ttk.Button(actions,text="Ubah data",command=self.reset)
        self.unhandle_button = ttk.Button(actions,text="Tidak terlayani",style="Danger.TButton",command=lambda: self.failure_reason())
        self.cancel_visit_button = ttk.Button(actions,text="Tamu batal",command=lambda:self.failure_reason(canceled=True))

    def refresh(self):
        if self.busy:
            return
        if self.tabs.index(self.tabs.select()) == 0 and self.confirmed_input is None:
            selected = self.services[self.service.current()]["id_layanan"] if self.service.current() >= 0 and self.services else None
            def loaded(data):
                rows = data["layanan"]
                self.services = rows
                self.service.configure(values=[f"{r['nama_layanan']} — {rupiah(r['harga_dasar'])}" for r in rows])
                if rows:
                    self.service.current(next((i for i,r in enumerate(rows) if r["id_layanan"] == selected),0))
                else:
                    self.service.set("")
                source = data["source"]
                self.source.configure(text=f"Sumber: {source['database']} | {source['mode']} | {len(rows)} layanan")
            self.request("GET","/catalog",loaded)
        elif self.tabs.index(self.tabs.select()) == 1:
            self.request("GET","/live",self.show_ongoing)

    def reset(self):
        if self.busy:
            return
        self.preview = self.confirmed_input = None
        self.name.state(["!disabled"])
        self.phone.state(["!disabled"])
        self.email.state(["!disabled"])
        self.service.configure(state="readonly")
        self.confirm_button.configure(text="Cari staf")
        self.confirm_button.state(["!disabled"])
        self.cancel_button.pack_forget()
        self.unhandle_button.pack_forget()
        self.cancel_visit_button.pack_forget()
        self.recommendation.configure(text="02 / Pilih layanan, lalu cari staf yang tersedia.")
        self.message.configure(text="")

    def confirm(self):
        if self.busy:
            return
        if self.confirmed_input is not None:
            self.accept()
            return
        if self.service.current() < 0:
            self.message.configure(text="Pilih layanan terlebih dahulu.",style="Error.TLabel")
            return
        body = {"nama_lengkap":self.name.get(),"no_hp":self.phone.get(),"email":self.email.get(),
                "id_layanan":self.services[self.service.current()]["id_layanan"]}
        def preview(result):
            self.preview = result["karyawan"]
            self.preview_price = result["layanan"]["harga_dasar"]
            index = self.service.current()
            self.services[index] = dict(self.services[index],harga_dasar=self.preview_price)
            self.service.configure(values=[f"{r['nama_layanan']} — {rupiah(r['harga_dasar'])}" for r in self.services])
            self.service.current(index)
            self.confirmed_input = body
            for entry in (self.name,self.phone,self.email,self.service):
                entry.state(["disabled"])
            self.confirm_button.configure(text="Mulai layanan")
            self.confirm_button.state(["!disabled" if self.preview else "disabled"])
            self.cancel_button.pack(side="left",padx=10)
            self.unhandle_button.pack(side="left")
            self.cancel_visit_button.pack(side="left",padx=8)
            text = (f"{self.preview['nama']} | Akumulasi: {rupiah(self.preview['akumulasi_nilai'])}\n"
                    "Skill sesuai • Tidak sedang bekerja. Siap menerima pekerjaan?" if self.preview else
                    "Tidak siap: belum ada karyawan tersedia dengan skill yang sesuai.\nPilih Ubah data untuk kembali, atau Tidak terlayani untuk mencatat kunjungan ini.")
            self.recommendation.configure(text=text)
        self.request("POST","/live/preview",preview,json=body)

    def failure_reason(self,canceled=False):
        if not self.busy and self.confirmed_input is not None:
            ReasonDialog(self,"Alasan tamu batal" if canceled else "Alasan tidak terlayani",
                         lambda reason:self.accept(True,reason,canceled))

    def accept(self, unhandled=False, alasan=None, canceled=False):
        if self.busy or self.confirmed_input is None or (not unhandled and not self.preview):
            return
        body = dict(self.confirmed_input,unhandled=unhandled,
                    id_karyawan=self.preview["id_karyawan"] if self.preview else None,alasan=alasan,canceled=canceled,
                    harga_diharapkan=self.preview_price)
        def accepted(row):
            self.reset()
            self.name.delete(0,"end")
            self.phone.delete(0,"end")
            self.email.delete(0,"end")
            if unhandled:
                self.message.configure(text="Tamu batal sudah tercatat di riwayat." if canceled else "Tamu tidak terlayani sudah tercatat di riwayat.")
            else:
                self.tabs.select(1)
                self.refresh()
        self.request("POST","/live",accepted,json=body)

    def show_ongoing(self, rows):
        self.ongoing_rows = rows
        for widget in self.ongoing.body.winfo_children():
            widget.destroy()
        if not rows:
            ttk.Label(self.ongoing.body,text="Belum ada customer ongoing.",padding=20).pack(anchor="w")
        for row in rows:
            card = ttk.Frame(self.ongoing.body,style="Card.TFrame",padding=18)
            card.pack(fill="x",pady=(0,10))
            ttk.Button(card,text="Lanjutkan feedback" if row["status_pembayaran"] == "Lunas" else "Bayar",
                       style="Primary.TButton",command=lambda r=row:self.open_payment(r)).pack(side="right",padx=(16,0))
            if row["status_pembayaran"] == "Belum Lunas":
                ttk.Button(card,text="Tamu batal",command=lambda r=row:ReasonDialog(self,"Alasan tamu batal",
                    lambda reason:self.request("POST",f"/live/{r['id_transaksi']}/cancel",lambda _:self.refresh(),json={"alasan":reason}))).pack(side="right")
            ttk.Label(card,text=row["nama_lengkap"],style="CardTitle.TLabel").pack(anchor="w")
            for job in row["layanan"]:
                ttk.Label(card,text=f"{job['nama_layanan']} • {job['nama_karyawan']} • {rupiah(job['harga_disepakati'])}",
                          wraplength=500).pack(anchor="w",pady=(7,0))
            ttk.Label(card,text=f"Total: {rupiah(row['total_tagihan'])} | {row['status_pembayaran']}",style="Muted.TLabel").pack(anchor="w",pady=(8,0))

    def open_payment(self, row):
        if self.payment_dialog and self.payment_dialog.winfo_exists():
            self.payment_dialog.lift()
            return
        self.payment_dialog = PaymentDialog(self,row)

    def destroy(self):
        if self.payment_dialog and self.payment_dialog.winfo_exists():
            self.payment_dialog.destroy()
        super().destroy()


class PaymentDialog(tk.Toplevel):
    def __init__(self, live, row):
        super().__init__(live)
        self.live, self.row = live,row
        self.title("Pembayaran • " + row["nama_lengkap"])
        self.geometry("620x580")
        self.minsize(520,420)
        self.transient(live.winfo_toplevel())
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.page = ApiPage(self,live.api)
        self.page.pack(fill="both",expand=True)
        ttk.Label(self.page,text=row["nama_lengkap"],style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(self.page,text=f"Total pembayaran: {rupiah(row['total_tagihan'])}",style="Summary.TLabel").pack(fill="x",pady=16)
        self.content = ttk.Frame(self.page)
        self.content.pack(fill="both",expand=True)
        self.reviews = []
        if row["status_pembayaran"] == "Lunas":
            self.feedback()
        else:
            ttk.Label(self.content,text="Metode pembayaran").pack(anchor="w")
            self.method = ttk.Combobox(self.content,values=("QRIS","Debit","Cash"),state="readonly")
            self.method.current(0)
            self.method.pack(fill="x",pady=12)
            ttk.Label(self.content,text="Konfirmasi setelah pembayaran diterima.",wraplength=480).pack(anchor="w")
            self.pay_button = ttk.Button(self.content,text="Konfirmasi pembayaran",style="Primary.TButton",command=self.pay)
            self.pay_button.pack(anchor="e",pady=20)

    def pay(self):
        method = "Tunai" if self.method.get() == "Cash" else self.method.get()
        self.page.request("POST",f"/live/{self.row['id_transaksi']}/pay",lambda r:self.feedback(),json={"metode":method})

    def feedback(self):
        for child in self.content.winfo_children():
            child.destroy()
        ttk.Label(self.content,text="Pembayaran tercatat. Rating dan feedback boleh dikosongkan.",wraplength=500).pack(anchor="w",pady=(0,10))
        self.submit_button = ttk.Button(self.content,text="Submit & selesaikan kunjungan",style="Primary.TButton",command=self.submit)
        self.submit_button.pack(side="bottom",fill="x",pady=(12,0))
        area = ScrollArea(self.content)
        area.pack(fill="both",expand=True)
        for job in self.row["layanan"]:
            frame = ttk.Frame(area.body,padding=10)
            frame.pack(fill="x")
            ttk.Label(frame,text=f"{job['nama_layanan']} • {job['nama_karyawan']}",wraplength=470).pack(anchor="w")
            ttk.Label(frame,text="Rating (opsional)").pack(anchor="w",pady=(8,0))
            rating = ttk.Combobox(frame,values=("",1,2,3,4,5),state="readonly",width=8)
            rating.pack(anchor="w",pady=5)
            ttk.Label(frame,text="Feedback layanan (opsional, maksimal 1000 karakter)").pack(anchor="w")
            feedback = tk.Text(frame,height=3,wrap="word",font=("Segoe UI",10))
            feedback.pack(fill="x",pady=5)
            self.reviews.append((job["id_penugasan"],rating,feedback))

    def submit(self):
        body = {"reviews":[{"id_penugasan":i,"rating":int(r.get()) if r.get() else None,
                            "feedback":f.get("1.0","end-1c")} for i,r,f in self.reviews]}
        def done(result):
            self.destroy()
            self.live.refresh()
        self.page.request("POST",f"/live/{self.row['id_transaksi']}/close",done,json=body)

    def close(self):
        if not self.page.busy:
            self.destroy()
            self.live.refresh()


class HistoryPage(ApiPage):
    def __init__(self,parent,api,kind):
        super().__init__(parent,api)
        self.configure(padding=8)
        self.message.pack_configure(pady=(4,0))
        self.kind = kind
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x",pady=(0,12))
        ttk.Label(toolbar,text="Cari nama").pack(side="left")
        self.search = ttk.Entry(toolbar)
        self.search.pack(side="left",fill="x",expand=True,padx=10)
        self.search.bind("<Return>",lambda e:self.refresh())
        ttk.Button(toolbar,text="Cari",command=self.refresh).pack(side="left")
        if kind == "employees":
            actions = ttk.Frame(self)
            actions.pack(fill="x",pady=(0,10))
            self.account_button = ttk.Button(actions,text="Akun staf",command=self.accounts,state="disabled")
            self.account_button.pack(side="left",padx=(10,0))
            ttk.Button(actions,text="Tambah karyawan",command=self.add_staff).pack(side="left",padx=(8,0))
            self.skills_button = ttk.Button(actions,text="Edit skill",command=self.edit_skills,state="disabled")
            self.skills_button.pack(side="left",padx=(8,0))
            ttk.Button(actions,text="Hapus staf",command=self.delete_staff).pack(side="left",padx=(8,0))
        people_parent = detail_parent = self
        if kind == "employees":
            content = ttk.Frame(self)
            content.pack(fill="both",expand=True)
            people_parent = ttk.Frame(content,width=220)
            people_parent.pack(side="left",fill="y",padx=(0,12))
            people_parent.pack_propagate(False)
            detail_parent = ttk.Frame(content)
            detail_parent.pack(side="left",fill="both",expand=True)
        self.people = DataTable(people_parent,(("id","ID",45),("nama","Nama",160),("info","Telepon / Peran",160),("email","Email",200)),"Tidak ada nama yang cocok.")
        self.people.tree.configure(height=2 if kind == "employees" else 4)
        self.people.pack(fill="both" if kind == "employees" else "x",expand=kind == "employees")
        if kind == "employees":
            self.people.tree.configure(displaycolumns=("nama","info"))
            self.people.tree.column("nama",width=120,minwidth=120)
            self.people.tree.column("info",width=90,minwidth=90)
            self.people.tree.heading("info",text="Peran")
            self.people.empty_label.configure(wraplength=190)
        self.people.tree.bind("<<TreeviewSelect>>",lambda e:self.select())
        self.heading = ttk.Label(self,text="Pilih nama untuk melihat history layanan.",style="CardTitle.TLabel")
        self.heading.pack(anchor="w",pady=8)
        history_parent = self
        if kind == "employees":
            self.heading.pack_forget()
            period = ttk.Frame(detail_parent)
            period.pack(fill="x",pady=(0,8))
            ttk.Label(period,text="Bulan").pack(side="left")
            self.month = ttk.Combobox(period,values=("Bulan ini",),state="readonly",width=12)
            self.month.set("Bulan ini")
            self.month.pack(side="left",padx=8)
            self.month.bind("<<ComboboxSelected>>",lambda e:self.select())
            ttk.Button(period,text="Muat ulang",command=self.select).pack(side="right")
            self.details = ttk.Notebook(detail_parent)
            self.details.pack(fill="both",expand=True)
            summary = ScrollArea(self.details)
            history_parent = ttk.Frame(self.details,padding=8)
            recap = ttk.Frame(self.details,padding=8)
            self.details.add(summary,text="Penghasilan")
            self.details.add(history_parent,text="Layanan")
            self.details.add(recap,text="Riwayat bulan")
            ttk.Label(recap,text="Klik dua kali bulan, atau pilih lalu tekan Enter, untuk membuka rinciannya.",
                      style="Muted.TLabel",wraplength=600).pack(anchor="w",pady=(0,8))
            self.heading.destroy()
            self.heading = ttk.Label(summary.body,text="Pilih nama untuk melihat penghasilan bulanan.",
                                     style="CardTitle.TLabel",font=("Segoe UI",11,"bold"),wraplength=600)
            self.heading.pack(anchor="w",padx=8,pady=(4,4))
            values = ttk.Frame(summary.body)
            values.pack(fill="x",padx=8)
            values.columnconfigure((0,1),weight=1,uniform="income")
            for column,(title,attribute) in enumerate((("Nilai layanan dihasilkan","income_value"),("Komisi karyawan","income_commission"))):
                card = ttk.Frame(values,style="Card.TFrame",padding=8)
                card.grid(row=0,column=column,sticky="nsew",padx=(0,8) if column == 0 else (0,0))
                ttk.Label(card,text=title,style="Muted.TLabel",font=("Segoe UI",10)).pack(anchor="w")
                amount = ttk.Label(card,text="-",font=("Segoe UI",16,"bold"),foreground=ACCENT,wraplength=280)
                amount.pack(anchor="w",pady=(6,0))
                setattr(self,attribute,amount)
            self.income_note = ttk.Label(summary.body,text="Pilih staf untuk melihat penghasilan bulan ini.",style="Muted.TLabel",wraplength=620)
            self.income_note.pack(anchor="w",padx=8,pady=(10,8))
            def resize_summary(event):
                self.income_note.configure(wraplength=max(200,event.width-16))
                self.heading.configure(wraplength=max(200,event.width-16))
                for column,card in enumerate(values.winfo_children()):
                    card.grid_configure(row=column if event.width < 520 else 0,column=0 if event.width < 520 else column,
                                        columnspan=2 if event.width < 520 else 1,pady=(0,4))
            summary.body.bind("<Configure>",resize_summary,add="+")
            self.recap = DataTable(recap,(("month","Bulan",95),("count","Layanan",75),("value","Nilai layanan",150),
                ("commission","Komisi",140),("paid","Komisi transaksi lunas",180)),"Belum ada pekerjaan selesai.")
            self.recap.pack(fill="both",expand=True)
            self.recap.tree.bind("<Double-1>",lambda e:self.open_month())
            self.recap.tree.bind("<Return>",lambda e:self.open_month())
        columns = [("id","ID",45),("layanan","Layanan",150),("customer","Customer",130),
            ("karyawan","Karyawan",120),("harga","Harga",120),("rating","Rating",60),
            ("feedback","Feedback layanan",220),("tanggal","Selesai (WIB)" if kind == "employees" else "Tanggal",155),("status","Status",100)]
        if kind == "employees":
            columns.extend((("commission","Komisi tercatat",140),("payment","Pembayaran customer",150)))
        columns.append(("edited","Perubahan",150))
        self.history = DataTable(history_parent,columns,"Belum ada layanan selesai pada bulan terpilih." if kind == "employees" else "Belum ada history layanan.")
        self.history.tree.configure(displaycolumns=("id","status","edited",*(key for key,_,_ in columns if key not in ("id","status","edited"))))
        self.history_rows = {}
        edit_bar = ttk.Frame(history_parent)
        edit_bar.pack(fill="x",pady=(0,6))
        self.edit_button = ttk.Button(edit_bar,text="Koreksi / jejak perubahan",command=self.edit_selected,state="disabled")
        self.edit_button.pack(side="right")
        self.history.pack(fill="both",expand=True)
        self.history.tree.bind("<<TreeviewSelect>>",lambda e:self.edit_button.state(
            ["!disabled" if self.history.tree.selection() else "disabled"]))

    def refresh(self):
        def loaded(rows):
            self.people.set_rows((r["id_customer"],r["nama_lengkap"],r.get("no_hp") or "-",r.get("email") or "-")
                                 if self.kind == "customers" else (r["id_karyawan"],r["nama"],r["role"],"-") for r in rows)
            self.history.set_rows([])
            self.heading.configure(text="Pilih nama untuk melihat history layanan.")
            self.select()
        self.request("GET",f"/management/{self.kind}",loaded,params={"q":self.search.get()})

    def select(self):
        selection = self.people.tree.selection()
        self.history_rows = {}
        self.history.set_rows([])
        if self.kind == "employees":
            self.account_button.state(["!disabled" if selection else "disabled"])
            self.skills_button.state(["!disabled" if selection else "disabled"])
            self.income_value.configure(text="-")
            self.income_commission.configure(text="-")
            self.income_note.configure(text="Memuat penghasilan..." if selection else "Pilih staf untuk melihat penghasilan.")
            self.heading.configure(text="Memuat penghasilan staf terpilih..." if selection else "Pilih nama untuk melihat penghasilan bulanan.")
            self.history.set_rows([])
            self.recap.set_rows([])
        if not selection or self.busy:
            return
        values = self.people.tree.item(selection[0],"values")
        if self.kind == "employees":
            chosen = self.month.get()
            def income_loaded(data):
                current = self.people.tree.selection()
                if not current or self.people.tree.item(current[0],"values")[0] != values[0] or self.month.get() != chosen:
                    self.select()
                    return
                self.heading.configure(text=f"Penghasilan / {data['karyawan']['nama']} / {data['bulan']}")
                totals = data["ringkasan"]
                self.income_value.configure(text=rupiah(totals["nilai_layanan"]))
                self.income_commission.configure(text=rupiah(totals["komisi"]))
                self.income_note.configure(text=f"{totals['jumlah_layanan']} layanan selesai sejak tanggal 1 bulan {data['bulan']}.\n"
                    f"Komisi transaksi lunas: {rupiah(totals['komisi_transaksi_lunas'])}. "
                    f"Belum lunas: {rupiah(Decimal(str(totals['komisi']))-Decimal(str(totals['komisi_transaksi_lunas'])))}.\n"
                    "Komisi tercatat belum berarti gaji sudah dibayarkan; gaji pokok belum dihitung.")
                options = sorted({r["bulan"] for r in data["riwayat_bulanan"]} | {data["bulan"],data["bulan_berjalan"]},reverse=True)
                self.month.configure(values=["Bulan ini"]+options)
                self.history_rows = {str(r["id_penugasan"]):r for r in data["pekerjaan"]}
                self.recap.set_rows((r["bulan"],r["jumlah_layanan"],rupiah(r["nilai_layanan"]),rupiah(r["komisi"]),
                    rupiah(r["komisi_transaksi_lunas"])) for r in data["riwayat_bulanan"])
                self.history.set_rows((r["id_penugasan"],r["nama_layanan"],r["nama_lengkap"],r["nama_karyawan"],
                    rupiah(r["harga_disepakati"]),r["rating_customer"] or "—",r.get("feedback") or "—",
                    str(r["waktu_selesai"]).replace("T"," ")[:19],r["status_tugas"],rupiah(r["komisi_tercatat"]),
                    r["status_pembayaran"],f"Diedit {r['edit_version']} kali" if r.get("edit_version") else "Asli") for r in data["pekerjaan"])
            self.request("GET",f"/management/employees/{values[0]}/income",income_loaded,
                         on_error=lambda error:self.income_note.configure(text="Penghasilan belum dapat dimuat. Klik Muat ulang untuk mencoba lagi."),
                         params={} if chosen == "Bulan ini" else {"month":chosen})
            return
        def loaded(rows):
            self.heading.configure(text="History • " + values[1])
            current = self.people.tree.selection()
            if not current or self.people.tree.item(current[0],"values")[0] != values[0]:
                self.select()
                return
            self.history.set_rows((r["id_penugasan"],r["nama_layanan"],r["nama_lengkap"],r["nama_karyawan"],
                rupiah(r["harga_disepakati"]),r["rating_customer"] or "—",r.get("feedback") or "—",
                str(r["waktu_mulai"]).replace("T"," ")[:19],r["status_tugas"],
                f"Diedit {r['edit_version']} kali" if r.get("edit_version") else "Asli") for r in rows)
            self.history_rows = {str(r["id_penugasan"]):r for r in rows}
        self.request("GET",f"/management/{self.kind}/{values[0]}",loaded)

    def edit_selected(self):
        selected = self.history.tree.selection()
        if not selected or self.busy:
            return
        row = self.history_rows.get(str(self.history.tree.item(selected[0],"values")[0]))
        if not row:
            return
        if row.get("jenis") != "kunjungan" and row["status_tugas"] != "Selesai":
            self.message.configure(text="Pilih layanan selesai atau baris kunjungan batal/tidak terlayani.",style="Error.TLabel")
            return
        HistoryEditDialog(self,self.api,row,self.select)

    def open_month(self):
        selection = self.recap.tree.selection()
        if selection:
            month = self.recap.tree.item(selection[0],"values")[0]
            if self.month.get() != month:
                self.month.set(month)
                self.details.select(0)
                self.select()

    def delete_staff(self):
        selected = self.people.tree.selection()
        if not selected or self.busy:
            return
        values = self.people.tree.item(selected[0],"values")
        if messagebox.askyesno("Hapus karyawan",f"Hapus {values[1]}? Data yang memiliki akun atau riwayat tidak dapat dihapus.",parent=self):
            self.request("DELETE",f"/staff/{values[0]}",lambda result:self.refresh())

    def add_staff(self):
        StaffDialog(self,self.api,self.staff_saved)

    def staff_saved(self, row):
        if self.busy:
            self.after(100,lambda:self.staff_saved(row))
            return
        self.search.delete(0,"end")
        self.refresh()

    def edit_skills(self):
        selected = self.people.tree.selection()
        if selected:
            values = self.people.tree.item(selected[0],"values")
            StaffSkillsDialog(self,self.api,int(values[0]),values[1])

    def accounts(self):
        selected = self.people.tree.selection()
        if not selected:
            return
        values = self.people.tree.item(selected[0],"values")
        window = tk.Toplevel(self)
        window.title("Akun staf / " + values[1])
        window.geometry("540x540")
        window.minsize(500,520)
        window.transient(self.winfo_toplevel())
        page = EmployeeAccountsPage(window,self.api,{"id_karyawan":int(values[0]),"nama":values[1]})
        page.pack(fill="both",expand=True)
        page.refresh()


class StaffDialog(tk.Toplevel):
    def __init__(self,parent,api,on_saved):
        super().__init__(parent)
        self.title("Tambah karyawan")
        self.transient(parent.winfo_toplevel())
        self.page = ApiPage(self,api)
        self.page.pack(fill="both",expand=True)
        self.entries = {}
        for key,label in (("nama","Nama karyawan"),("kontak","Kontak"),("persentase_komisi","Komisi (%)")):
            ttk.Label(self.page,text=label).pack(anchor="w")
            entry = ttk.Entry(self.page)
            entry.pack(fill="x",pady=(4,10))
            self.entries[key] = entry
        self.entries["persentase_komisi"].insert(0,"30")
        ttk.Label(self.page,text="Peran").pack(anchor="w")
        self.role = ttk.Combobox(self.page,values=("Stylist","Therapist","Manager","Kasir"),state="readonly")
        self.role.current(0)
        self.role.pack(fill="x",pady=(4,12))
        self.on_saved = on_saved
        ttk.Button(self.page,text="Simpan karyawan",command=self.save).pack(fill="x")
        self.entries["nama"].focus_set()

    def save(self):
        body = {k:e.get() for k,e in self.entries.items()}
        body["role"] = self.role.get()
        def saved(row):
            self.on_saved(row)
            self.destroy()
        self.page.request("POST","/staff",saved,json=body)


class StaffSkillsDialog(tk.Toplevel):
    def __init__(self,parent,api,employee_id,name):
        super().__init__(parent)
        self.title("Edit skill / " + name)
        self.transient(parent.winfo_toplevel())
        self.employee_id = employee_id
        self.page = ApiPage(self,api)
        self.page.pack(fill="both",expand=True)
        ttk.Label(self.page,text="Pilih tingkat keahlian; - berarti tidak memiliki skill.",wraplength=440).pack(anchor="w")
        self.fields = {}
        self.save_button = ttk.Button(self.page,text="Simpan skill",command=self.save,state="disabled")
        self.save_button.pack(side="bottom",fill="x",pady=10)
        self.area = ScrollArea(self.page)
        self.area.pack(fill="both",expand=True)
        self.geometry("520x480")
        self.page.request("GET","/skills",self.catalog_loaded)

    def catalog_loaded(self,rows):
        for row in rows:
            ttk.Label(self.area.body,text=row["nama_skill"]).pack(anchor="w")
            field = ttk.Combobox(self.area.body,values=("-","Junior","Senior","Master"),state="readonly")
            field.set("-")
            field.pack(fill="x",pady=(4,10))
            self.fields[row["id_skill"]] = field
        def loaded(skills):
            for key,field in self.fields.items():
                field.set(skills.get(str(key),skills.get(key,"-")))
            self.save_button.state(["!disabled"])
        self.page.request("GET",f"/staff/{self.employee_id}/skills",loaded)

    def save(self):
        if self.save_button.instate(["disabled"]):
            return
        skills = {key:field.get() for key,field in self.fields.items() if field.get() != "-"}
        self.page.request("PUT",f"/staff/{self.employee_id}/skills",lambda result:
                          self.page.message.configure(text="Skill karyawan tersimpan."),json={"skills":skills})


class AddServiceDialog(tk.Toplevel):
    def __init__(self,parent,service=None):
        super().__init__(parent)
        self.parent = parent
        self.service = service
        self.title("Edit layanan salon" if service else "Tambah layanan salon")
        self.geometry("640x590")
        self.minsize(560,550)
        self.transient(parent.winfo_toplevel())
        self.page = ApiPage(self,parent.api)
        self.page.pack(fill="both",expand=True)
        ttk.Label(self.page,text="Edit layanan" if service else "Tambah layanan",style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(self.page,text="Isi layanan yang dijual salon dan pilih keahlian staf yang dibutuhkan.",
                  wraplength=560,style="Muted.TLabel").pack(anchor="w",pady=(6,14))
        form = ttk.Frame(self.page)
        form.pack(fill="x")
        form.columnconfigure((0,1),weight=1,uniform="service")
        self.fields = {}
        for index,(key,label,initial) in enumerate((("nama_layanan","Nama layanan",""),("kategori","Kategori",""),
                ("harga_dasar","Harga (contoh 150000)",""),("estimasi_durasi_menit","Durasi (menit)","30"))):
            row,col = divmod(index,2)
            ttk.Label(form,text=label).grid(row=row*2,column=col,sticky="w",padx=6,pady=(8,4))
            entry = ttk.Entry(form)
            entry.insert(0,str(service[key]) if service else initial)
            entry.grid(row=row*2+1,column=col,sticky="ew",padx=6)
            self.fields[key] = entry
        ttk.Label(self.page,text="Keahlian yang dibutuhkan").pack(anchor="w",pady=(16,4))
        self.skill = ttk.Combobox(self.page,state="readonly")
        self.skill.pack(fill="x")
        ttk.Label(self.page,text="Harga ditulis tanpa Rp atau pemisah ribuan. Keahlian tanpa staf tetap bisa disimpan, "
            "tetapi layanannya belum bisa ditugaskan.",wraplength=550,style="Muted.TLabel").pack(anchor="w",pady=12)
        self.submit_button = ttk.Button(self.page,text="Simpan layanan",style="Primary.TButton",command=self.submit,state="disabled")
        self.submit_button.pack(anchor="e",pady=8)
        self.skills = []
        def loaded(rows):
            self.skills = rows
            self.skill.configure(values=[f"{s['nama_skill']} / {s['jumlah_karyawan']} staf" for s in rows])
            if rows:
                self.skill.current(next((i for i,r in enumerate(rows) if service and r["id_skill"] == service["id_skill_dibutuhkan"]),0))
                self.submit_button.state(["!disabled"])
            else:
                self.page.message.configure(text="Belum ada keahlian di database. Siapkan master keahlian terlebih dahulu.")
        self.page.request("GET","/skills",loaded)
        self.fields["nama_layanan"].focus_set()

    def submit(self):
        if self.page.busy or self.skill.current() < 0:
            return
        body = {key:entry.get().strip() for key,entry in self.fields.items()}
        if not body["nama_layanan"] or not body["kategori"]:
            self.page.message.configure(text="Nama layanan dan kategori wajib diisi.",style="Error.TLabel")
            return
        try:
            body["estimasi_durasi_menit"] = int(body["estimasi_durasi_menit"])
        except ValueError:
            self.page.message.configure(text="Durasi harus berupa jumlah menit, contoh 30.",style="Error.TLabel")
            return
        body["id_skill_dibutuhkan"] = self.skills[self.skill.current()]["id_skill"]
        def saved(row):
            self.parent.refresh(saved_id=row["id_layanan"],notice=f"Layanan {row['nama_layanan']} tersimpan di sumber data aktif.")
            self.destroy()
        self.page.request("PUT" if self.service else "POST",
                          f"/layanan/{self.service['id_layanan']}" if self.service else "/layanan",saved,json=body)


class ServicesPage(ApiPage):
    def __init__(self,parent,api):
        super().__init__(parent,api)
        self.configure(padding=12)
        self.rows = {}
        self.dialog = None
        heading = ttk.Frame(self)
        heading.pack(fill="x")
        ttk.Label(heading,text="Layanan salon",style="CardTitle.TLabel").pack(side="left")
        ttk.Button(heading,text="Tambah layanan",style="Primary.TButton",command=self.add).pack(side="right")
        ttk.Button(heading,text="Muat ulang",command=self.refresh).pack(side="right",padx=8)
        ttk.Button(heading,text="Edit layanan",command=self.edit_service).pack(side="right",padx=8)
        ttk.Button(heading,text="Hapus layanan",command=self.delete_service).pack(side="right",padx=8)
        self.source = ttk.Label(self,text="Memuat layanan dari server...",style="Muted.TLabel",wraplength=650)
        self.source.pack(anchor="w",pady=(8,12))
        price_bar = ttk.Frame(self)
        price_bar.pack(side="bottom",fill="x",pady=(12,0))
        self.selected = ttk.Label(price_bar,text="Pilih layanan untuk mengubah harga.",wraplength=600)
        self.selected.pack(anchor="w",pady=(0,6))
        ttk.Label(price_bar,text="Harga baru").pack(side="left")
        self.price = ttk.Entry(price_bar,width=18)
        self.price.pack(side="left",padx=10)
        self.save_button = ttk.Button(price_bar,text="Simpan harga",style="Primary.TButton",command=self.save_price,state="disabled")
        self.save_button.pack(side="left")
        self.table = DataTable(self,(("id","ID",55),("name","Layanan",210),("category","Kategori",100),
            ("price","Harga",135),("skill","Keahlian",160),("duration","Menit",65)),"Belum ada layanan. Klik Tambah layanan untuk memulai.")
        self.table.pack(fill="both",expand=True)
        self.table.tree.bind("<<TreeviewSelect>>",lambda e:self.select())

    def refresh(self,*,saved_id=None,notice=None):
        def loaded(data):
            self.rows = {str(r["id_layanan"]):r for r in data["layanan"]}
            source = data["source"]
            self.source.configure(text=f"Sumber: {source['database']} | {source['mode']} | {len(self.rows)} layanan. "
                "Daftar ini sama dengan pilihan layanan di Registrasi.")
            self.table.set_rows((r["id_layanan"],r["nama_layanan"],r["kategori"],rupiah(r["harga_dasar"]),
                r.get("nama_skill") or f"Skill {r['id_skill_dibutuhkan']}",r["estimasi_durasi_menit"]) for r in self.rows.values())
            if saved_id is not None:
                item = next((i for i in self.table.tree.get_children() if self.table.tree.item(i,"values")[0] == str(saved_id)),None)
                if item:
                    self.table.tree.selection_set(item)
                    self.table.tree.see(item)
            self.select()
            if notice:
                self.message.configure(text=notice)
        self.request("GET","/catalog",loaded)

    def select(self):
        selected = self.table.tree.selection()
        self.price.delete(0,"end")
        self.save_button.state(["!disabled" if selected else "disabled"])
        if not selected:
            self.selected.configure(text="Pilih layanan untuk mengubah harga.")
            return
        row = self.rows[self.table.tree.item(selected[0],"values")[0]]
        self.selected.configure(text=f"Ubah harga: {row['nama_layanan']} (ID {row['id_layanan']})")
        self.price.insert(0,str(row["harga_dasar"]))

    def add(self):
        if self.dialog and self.dialog.winfo_exists():
            self.dialog.lift()
            return
        self.dialog = AddServiceDialog(self)

    def edit_service(self):
        selected = self.table.tree.selection()
        if selected and not self.busy:
            if self.dialog and self.dialog.winfo_exists():
                self.dialog.lift()
                return
            self.dialog = AddServiceDialog(self,self.rows[self.table.tree.item(selected[0],"values")[0]])

    def delete_service(self):
        selected = self.table.tree.selection()
        if not selected or self.busy:
            return
        row = self.rows[self.table.tree.item(selected[0],"values")[0]]
        if messagebox.askyesno("Hapus layanan",f"Hapus {row['nama_layanan']}? Layanan yang memiliki riwayat tidak dapat dihapus.",parent=self):
            self.request("DELETE",f"/layanan/{row['id_layanan']}",lambda result:self.refresh())

    def save_price(self):
        selected = self.table.tree.selection()
        if not selected or self.busy:
            return
        row = self.rows[self.table.tree.item(selected[0],"values")[0]]
        def saved(changed):
            self.refresh(saved_id=changed["id_layanan"],notice="Harga tersimpan. Kunjungan baru memakai harga terbaru; riwayat lama tetap.")
        self.request("PATCH",f"/layanan/{row['id_layanan']}/harga",saved,json={"harga_dasar":self.price.get().strip()})


class ManagementPage(ApiPage):
    def __init__(self,parent,api):
        super().__init__(parent,api)
        self.configure(padding=12)
        self.message.pack_forget()
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both",expand=True)
        self.customers = HistoryPage(self.tabs,api,"customers")
        self.employees = HistoryPage(self.tabs,api,"employees")
        self.services = ServicesPage(self.tabs,api)
        self.tabs.add(self.customers,text="Customer")
        self.tabs.add(self.employees,text="Karyawan")
        self.tabs.add(self.services,text="Layanan")
        self.tabs.bind("<<NotebookTabChanged>>",lambda e:self.refresh())

    def refresh(self):
        (self.customers,self.employees,self.services)[self.tabs.index(self.tabs.select())].refresh()


class Chart(ttk.Frame):
    def __init__(self,parent,title,rows,*,money=False,scalar=None,kind="bar"):
        super().__init__(parent)
        self.rows,self.money,self.scalar = rows,money,scalar
        self.kind = kind
        self.canvas = tk.Canvas(self,background="white",highlightthickness=0,height=75 if kind == "metric" else 175)
        bar = ttk.Scrollbar(self,orient="vertical",command=self.canvas.yview)
        if kind not in ("metric","line"):
            bar.pack(side="right",fill="y")
        self.canvas.pack(fill="both",expand=True)
        self.canvas.configure(yscrollcommand=bar.set)
        self.canvas.bind("<Configure>",lambda e:self.draw())
        self.canvas.bind("<MouseWheel>",lambda e:(self.canvas.yview_scroll(-int(e.delta/120),"units"),"break")[-1])

    def draw(self):
        c = self.canvas
        c.delete("all")
        width = max(c.winfo_width(),200)
        height = max(c.winfo_height(),70)
        c.configure(scrollregion=(0,0,width,height))
        if self.scalar is not None:
            size = 30
            while size > 12 and font.Font(family="Segoe UI",size=size,weight="bold").measure(str(self.scalar)) > width-24:
                size -= 1
            c.create_text(width/2,height/2,text=str(self.scalar),fill=ACCENT,font=("Segoe UI",size,"bold"))
            return
        if not self.rows:
            c.create_text(width/2,60,text="Belum ada data pada periode ini",fill=MUTED,font=("Segoe UI",10))
            return
        if self.kind == "line":
            self.draw_line(width,height)
            return
        if self.kind == "donut":
            self.draw_donut(width)
            return
        maximum = max((float(v) for _,v in self.rows if v is not None),default=1) or 1
        for index,(label,value) in enumerate(self.rows):
            y = index * 78 + 14
            display = "Belum ada rating" if value is None else rupiah(value) if self.money else f"{float(value):g}"
            c.create_text(12,y,text=label,fill=INK,anchor="nw",font=("Segoe UI",10),width=width*0.52)
            c.create_text(width-12,y,text=display,fill=ACCENT,anchor="ne",font=("Segoe UI",10,"bold"))
            if self.kind == "rating":
                left,right = 20,width-20
                c.create_line(left,y+38,right,y+38,fill=BORDER,width=2)
                for tick in range(1,6):
                    x = left+(right-left)*(tick-1)/4
                    c.create_text(x,y+56,text=str(tick),fill=MUTED,font=("Segoe UI",9))
                if value is not None:
                    x = left+(right-left)*(float(value)-1)/4
                    c.create_oval(x-6,y+32,x+6,y+44,fill=ACCENT,outline="",tags="rating-point")
            else:
                c.create_rectangle(12,y+38,width-12,y+48,fill=SOFT,outline="")
                c.create_rectangle(12,y+38,12+(width-24)*float(value or 0)/maximum,y+48,fill=ACCENT,outline="",tags="bar")
        c.configure(scrollregion=(0,0,width,max(height,len(self.rows)*78+10)))

    def draw_line(self,width,height):
        c = self.canvas
        height = max(height,170)
        left,right,top,bottom = 108,width-25,22,height-34
        maximum = max(float(value) for _,value in self.rows) or 1
        for fraction in (0,.5,1):
            y = bottom-(bottom-top)*fraction
            c.create_line(left,y,right,y,fill=BORDER)
            c.create_text(left-8,y,text=rupiah(maximum*fraction),anchor="e",fill=MUTED,font=("Segoe UI",8))
        points = []
        for i,(label,value) in enumerate(self.rows):
            x = (left+right)/2 if len(self.rows) == 1 else left+(right-left)*i/(len(self.rows)-1)
            y = bottom-(bottom-top)*float(value)/maximum
            points.extend((x,y))
            if i in {0,len(self.rows)//2,len(self.rows)-1}:
                c.create_text(x,bottom+18,text=date.fromisoformat(label).strftime("%d/%m/%y"),fill=MUTED,font=("Segoe UI",8))
        if len(points) >= 4:
            c.create_line(*points,fill=ACCENT,width=3,tags="trend-line")
        if len(self.rows) <= 31:
            for x,y in zip(points[::2],points[1::2]):
                c.create_oval(x-4,y-4,x+4,y+4,fill=ACCENT,outline="white",tags="trend-point")
        c.configure(scrollregion=(0,0,width,height))

    def draw_donut(self,width):
        c = self.canvas
        rows = [(name,float(value)) for name,value in self.rows if value and value > 0]
        total = sum(value for _,value in rows)
        if not total:
            c.create_text(width/2,60,text="Belum ada layanan selesai",fill=MUTED,font=("Segoe UI",10))
            return
        rows = rows[:4]+[("Lainnya",sum(value for _,value in rows[4:]))] if len(rows) > 5 else rows
        colors = (ACCENT,"#B89959","#6D9181","#8B7298","#718EAA")
        size = min(125,int(width*.35))
        start = 90
        for (name,value),color in zip(rows,colors):
            extent = value/total*360
            if len(rows) == 1:
                c.create_oval(12,12,size+12,size+12,fill=color,outline="")
            else:
                c.create_arc(12,12,size+12,size+12,start=start,extent=extent,fill=color,outline="white",width=2,tags="donut-slice")
            start += extent
        c.create_oval(12+size*.23,12+size*.23,12+size*.77,12+size*.77,fill="white",outline="")
        c.create_text(12+size/2,12+size/2,text=f"{total:g}",fill=INK,font=("Segoe UI",18,"bold"))
        c.create_text(12+size/2,size+26,text="layanan selesai",fill=MUTED,font=("Segoe UI",9))
        for i,((name,value),color) in enumerate(zip(rows,colors)):
            y = 14+i*58
            c.create_rectangle(size+24,y+4,size+32,y+12,fill=color,outline="")
            c.create_text(size+40,y,text=name,anchor="nw",width=max(90,width-size-52),fill=INK,font=("Segoe UI",9))
            c.create_text(size+40,y+34,text=f"{value:g} layanan  /  {value/total:.0%}",anchor="nw",fill=MUTED,font=("Segoe UI",9))
        c.configure(scrollregion=(0,0,width,max(size+28,len(rows)*58+12)))


class DashboardPage(ApiPage):
    auto_refresh = True

    def __init__(self,parent,api):
        super().__init__(parent,api)
        self.data = None
        self.tiles = []
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x",pady=(0,12))
        ttk.Label(toolbar,text="Periode").pack(side="left")
        self.period = ttk.Combobox(toolbar,values=("Semua waktu","Hari ini","7 hari terakhir","30 hari terakhir"),state="readonly",width=20)
        self.period.current(0)
        self.period.pack(side="left",padx=10)
        self.period.bind("<<ComboboxSelected>>",lambda e:self.refresh())
        ttk.Button(toolbar,text="Muat ulang",command=self.refresh).pack(side="left")
        ttk.Label(self,text="Pemasukan: tanggal pembayaran. Layanan & performa: tanggal selesai. Batal/tidak terlayani: waktu kejadian.",
                  wraplength=750,style="Muted.TLabel").pack(anchor="w",pady=(0,10))
        self.charts = ScrollArea(self)
        self.charts.pack(fill="both",expand=True)
        self.grid_panel = self.charts.body
        self.grid_panel.columnconfigure((0,1),weight=1,uniform="panels")
        self.grid_panel.rowconfigure(0,minsize=125)
        self.grid_panel.rowconfigure((1,2),minsize=240)

    def refresh(self):
        params = {}
        days = {1:1,2:7,3:30}.get(self.period.current())
        if days:
            params = {"start":(date.today()-timedelta(days=days-1)).isoformat(),"end":date.today().isoformat()}
        self.request("GET","/dashboard",self.render,params=params)

    def render(self,data):
        if data == self.data:
            return
        self.data = data
        position = self.charts.canvas.yview()[0]
        for widget in self.grid_panel.winfo_children():
            widget.destroy()
        daily = {r["tanggal"]:r["total"] for r in data["harian"]}
        if daily:
            first,last = date.fromisoformat(min(daily)),date.fromisoformat(max(daily))
            daily = {(first+timedelta(days=i)).isoformat():daily.get((first+timedelta(days=i)).isoformat(),0)
                     for i in range((last-first).days+1)}
        self.tiles = [
            (f"Pemasukan / {data['transaksi']} transaksi",[],True,rupiah(data["pendapatan"]),"metric"),
            ("Tamu tidak terlayani",[],False,data["unhandled"],"metric"),
            ("Tren pemasukan harian",list(daily.items()),True,None,"line"),
            ("Komposisi layanan selesai",[(r["nama"],r["jumlah"]) for r in data["layanan"]],False,None,"donut"),
            ("Nilai layanan per karyawan",[(r["nama"],r["total"]) for r in data["karyawan"]],True,None,"bar"),
            ("Rating karyawan / skala 1-5",[(r["nama"],r["rating"]) for r in data["karyawan"]],False,None,"rating"),
        ]
        for index,tile in enumerate(self.tiles):
            title,rows,money,scalar,kind = tile
            panel = ttk.Frame(self.grid_panel,style="Card.TFrame",padding=8)
            panel.grid(row=index//2,column=index%2,sticky="nsew",padx=4,pady=4)
            header = ttk.Frame(panel)
            header.pack(fill="x")
            ttk.Label(header,text=title,font=("Segoe UI",10,"bold")).pack(side="left")
            ttk.Button(header,text="Detail",width=6,command=lambda t=tile:self.enlarge(t)).pack(side="right")
            Chart(panel,title,rows,money=money,scalar=scalar,kind=kind).pack(fill="both",expand=True,pady=(5,0))
        failures = ttk.Frame(self.grid_panel,style="Card.TFrame",padding=12)
        failures.grid(row=3,column=0,columnspan=2,sticky="nsew",padx=4,pady=4)
        ttk.Label(failures,text="Riwayat tamu batal / tidak terlayani",style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(failures,text="Pilih baris untuk membaca seluruh identitas dan alasan.",style="Muted.TLabel").pack(anchor="w",pady=(4,8))
        self.failed_rows = {str(r["id_reservasi"]):r for r in data.get("kunjungan_gagal",[])}
        self.failed_table = DataTable(failures,(("id","Kunjungan",80),("name","Nama",150),("phone","Telepon",140),
            ("email","Email",180),("time","Waktu WIB",165),("status","Status",130),("reason","Alasan",260)),"Belum ada kunjungan batal/tidak terlayani pada periode ini.")
        self.failed_table.tree.configure(height=4)
        self.failed_table.pack(fill="x")
        self.failed_table.set_rows((r["id_reservasi"],r["nama_lengkap"],r.get("no_hp") or "-",r.get("email") or "-",
            str(r["waktu_kejadian"]).replace("T"," ")[:19],r["status_tugas"],r.get("alasan_tidak_terlayani") or r.get("catatan_request") or "Belum dicatat")
            for r in self.failed_rows.values())
        self.failure_detail = tk.Text(failures,height=5,wrap="word",font=("Segoe UI",10),state="disabled")
        self.failure_detail.pack(fill="x",pady=(8,0))
        self.failed_table.tree.bind("<<TreeviewSelect>>",lambda e:self.show_failure())
        self.update_idletasks()
        self.charts.canvas.yview_moveto(position)

    def show_failure(self):
        selected = self.failed_table.tree.selection()
        if not selected:
            return
        row = self.failed_rows[str(self.failed_table.tree.item(selected[0],"values")[0])]
        text = (f"ID customer: {row['id_customer']} | {row['nama_lengkap']}\n"
                f"Telepon: {row.get('no_hp') or '-'} | Email: {row.get('email') or '-'}\n"
                f"{row['status_tugas']} | {str(row['waktu_kejadian']).replace('T',' ')[:19]} WIB | Layanan: {row.get('nama_layanan') or '-'}\n"
                f"Alasan: {row.get('alasan_tidak_terlayani') or row.get('catatan_request') or 'Belum dicatat'}")
        self.failure_detail.configure(state="normal")
        self.failure_detail.delete("1.0","end")
        self.failure_detail.insert("1.0",text)
        self.failure_detail.configure(state="disabled")

    def enlarge(self,tile):
        title,rows,money,scalar,kind = tile
        window = tk.Toplevel(self)
        window.title(title + " • " + self.period.get())
        window.geometry("940x660")
        ttk.Label(window,text=title,style="CardTitle.TLabel",padding=16).pack(anchor="w")
        window.transient(self.winfo_toplevel())
        window.bind("<Escape>",lambda e:window.destroy())
        if rows:
            table = DataTable(window,(("name","Tanggal / Nama",380),("value","Nilai",220)),"Belum ada data")
            table.tree.configure(height=4)
            table.set_rows((name,"Belum dinilai" if value is None else rupiah(value) if money else value) for name,value in rows)
            table.pack(side="bottom",fill="x",padx=16,pady=(0,16))
        Chart(window,title,rows,money=money,scalar=scalar,kind=kind).pack(fill="both",expand=True,padx=16,pady=(0,16))
