from decimal import Decimal
from queue import Empty, Queue
from threading import Thread
from tkinter import ttk

from salon_pos.client import SalonApi
from ui_theme import SOFT


class ApiPage(ttk.Frame):
    """Network I/O runs outside Tk; widget updates stay on the Tk thread."""
    def __init__(self, parent, api):
        super().__init__(parent, style="Card.TFrame", padding=24)
        self.api = api
        self.busy = False
        self._poll_id = None
        self.message = ttk.Label(self, style="Message.TLabel", wraplength=620)
        self.message.pack(side="bottom", fill="x", pady=(12, 0))

    def request(self, method, path, on_success, *, on_error=None, **kwargs):
        if self.busy:
            return
        self.busy = True
        self.message.configure(text="Menghubungi server...", style="Message.TLabel")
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
            self.message.configure(text="" if ok else value, style="Message.TLabel" if ok else "Error.TLabel")
            if ok:
                on_success(value)
            elif on_error:
                on_error(value)

        Thread(target=work, daemon=True).start()
        self._poll_id = self.after(50, poll)

    def destroy(self):
        if self._poll_id:
            self.after_cancel(self._poll_id)
        super().destroy()


class LoginPage(ApiPage):
    def __init__(self, parent, *, on_login):
        super().__init__(parent, SalonApi())
        self.on_login = on_login
        self.creating_owner = False
        ttk.Label(self,text="SELAMAT DATANG KEMBALI",style="Step.TLabel").pack(anchor="w",pady=(0,10))
        self.heading = ttk.Label(self, text="Masuk ke Salon POS", style="LoginTitle.TLabel")
        self.heading.pack(anchor="w")
        self.caption = ttk.Label(self, text="Memeriksa kesiapan akun...", style="Muted.TLabel", wraplength=400)
        self.caption.pack(anchor="w", pady=(8, 20))
        ttk.Label(self, text="Username", style="Field.TLabel").pack(anchor="w")
        self.username = ttk.Entry(self)
        self.username.pack(fill="x", pady=(6, 12))
        ttk.Label(self, text="Password", style="Field.TLabel").pack(anchor="w")
        self.password = ttk.Entry(self, show="*")
        self.password.pack(fill="x", pady=(6, 14))
        self.confirm_label = ttk.Label(self, text="Ulangi password", style="Field.TLabel")
        self.confirm = ttk.Entry(self, show="*")
        for entry in (self.username, self.password, self.confirm):
            entry.bind("<Return>", lambda event: self.login())
        self.submit_button = ttk.Button(self, text="Masuk", style="Primary.TButton", command=self.login, state="disabled")
        self.submit_button.pack(fill="x")
        ttk.Button(self, text="Periksa koneksi", command=self.refresh).pack(fill="x", pady=(10, 0))
        self.message.configure(wraplength=400)
        self.username.focus_set()

    def refresh(self):
        if self.busy:
            return
        self.submit_button.state(["disabled"])
        def loaded(result):
            self.creating_owner = result["needs_owner"]
            self.heading.configure(text="Buat akun owner pertama" if self.creating_owner else "Masuk ke Salon POS")
            self.caption.configure(text="Buat akun owner untuk mulai mengelola salon." if self.creating_owner
                                   else "Masuk dengan akun owner atau karyawan.")
            self.submit_button.configure(text="Buat akun owner" if self.creating_owner else "Masuk")
            if self.creating_owner:
                if not self.username.get():
                    self.username.insert(0, "owner")
                self.confirm_label.pack(before=self.submit_button, anchor="w")
                self.confirm.pack(before=self.submit_button, fill="x", pady=(6, 14))
            else:
                self.confirm_label.pack_forget()
                self.confirm.pack_forget()
            self.submit_button.state(["!disabled"])
        self.request("GET", "/auth/setup-status", loaded)

    def login(self):
        if self.busy or self.submit_button.instate(["disabled"]):
            return
        username, password = self.username.get().strip(), self.password.get()
        if not username or not password:
            self.message.configure(text="Username dan password wajib diisi.", style="Error.TLabel")
            return
        if self.creating_owner and password != self.confirm.get():
            self.message.configure(text="Konfirmasi password tidak sama.", style="Error.TLabel")
            return
        def accepted(result):
            self.api.headers = {"Authorization": "Bearer " + result["access_token"]}
            self.password.delete(0, "end")
            self.confirm.delete(0, "end")
            self.on_login(self.api, result["user"])
        path = "/auth/setup-owner" if self.creating_owner else "/auth/login"
        self.request("POST", path, accepted, json={"username": username, "password": password})


class DataTable(ttk.Frame):
    def __init__(self, parent, columns, empty_message):
        super().__init__(parent, style="Fields.TFrame")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.tree = ttk.Treeview(
            self, columns=[key for key, _, _ in columns], show="headings", selectmode="browse",
        )
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.tree.tag_configure("even", background="white")
        self.tree.tag_configure("odd", background=SOFT)
        for key, label, width in columns:
            self.tree.heading(key, text=label, anchor="w")
            self.tree.column(key, width=width, minwidth=width, stretch=True)

        vertical = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)

        self.empty_label = ttk.Label(self, text=empty_message, style="Muted.TLabel")
        self.empty_label.grid(row=2, column=0, sticky="w", pady=(8, 0))
        self.set_rows(())

    def set_rows(self, rows):
        selection = self.tree.selection()
        selected = self.tree.item(selection[0], "values")[0] if selection else None
        self.tree.delete(*self.tree.get_children())
        for index, row in enumerate(rows):
            item = self.tree.insert("", "end", values=row, tags=("odd" if index % 2 else "even",))
            if selected is not None and str(row[0]) == selected:
                self.tree.selection_set(item)
        if self.tree.get_children():
            self.empty_label.grid_remove()
        else:
            self.empty_label.grid()


def rupiah(value):
    return "Rp " + f"{Decimal(str(value)):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


class EmployeeAccountsPage(ApiPage):
    def __init__(self, parent, api, employee):
        super().__init__(parent, api)
        self.employee_id = employee["id_karyawan"]
        self.saved_username = None
        self.existing_account = False
        ttk.Label(self,text="AKUN LOGIN",style="Step.TLabel").pack(anchor="w",pady=(0,8))
        ttk.Label(self,text=employee["nama"],style="LoginTitle.TLabel").pack(anchor="w")
        self.caption = ttk.Label(self,text="Akun ini terhubung ke staf di atas; username tidak mengubah nama atau identitas staf.",
                                 style="Muted.TLabel",wraplength=440)
        self.caption.pack(anchor="w",pady=(8,20))
        self.username = ttk.Entry(self)
        self.password = ttk.Entry(self,show="*")
        self.confirm = ttk.Entry(self,show="*")
        for label,entry in (("Username",self.username),("Password (minimal 8 karakter)",self.password),
                            ("Ulangi password",self.confirm)):
            ttk.Label(self,text=label,style="Field.TLabel").pack(anchor="w")
            entry.pack(fill="x",pady=(6,12))
            entry.bind("<Return>",lambda e:self.submit())
        self.submit_button = ttk.Button(self,text="Buat akun",style="Primary.TButton",command=self.submit,state="disabled")
        self.submit_button.pack(fill="x",pady=(8,0))
        self.username.focus_set()

    def refresh(self):
        def loaded(result):
            account = next((u for u in result["accounts"] if u["id_karyawan"] == self.employee_id),None)
            self.existing_account = account is not None
            self.submit_button.state(["!disabled"])
            self.submit_button.configure(text="Simpan akun" if account else "Buat akun")
            if account:
                self.username.delete(0,"end")
                self.username.insert(0,account["username"])
                self.caption.configure(text=f"Akun aktif: {account['username']}. Kosongkan password untuk mempertahankannya. Perubahan akun mengakhiri sesi staf.")
            if self.saved_username:
                self.message.configure(text=f"Akun {self.saved_username} tersimpan di database.")
        self.request("GET","/accounts/employees",loaded)

    def submit(self):
        if self.busy or self.submit_button.instate(["disabled"]):
            return
        if self.password.get() != self.confirm.get():
            self.message.configure(text="Konfirmasi password tidak sama.",style="Error.TLabel")
            return
        def created(result):
            self.saved_username = result["username"]
            self.password.delete(0,"end")
            self.confirm.delete(0,"end")
            self.refresh()
        body = {"username":self.username.get(), "password":self.password.get()}
        if not self.existing_account:
            body["id_karyawan"] = self.employee_id
        self.request("PUT" if self.existing_account else "POST",
                     f"/accounts/employees/{self.employee_id}" if self.existing_account else "/accounts/employees",
                     created,json=body)
