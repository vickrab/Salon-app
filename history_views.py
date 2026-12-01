"""Dialogs for visit reasons and owner corrections with an audit trail."""
from datetime import datetime
import tkinter as tk
from tkinter import ttk

from views import ApiPage, rupiah


class ReasonDialog(tk.Toplevel):
    def __init__(self,parent,title,on_save):
        super().__init__(parent)
        self.title(title)
        self.geometry("520x330")
        self.transient(parent.winfo_toplevel())
        self.grab_set()
        body = ttk.Frame(self,padding=20)
        body.pack(fill="both",expand=True)
        ttk.Label(body,text=title,style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(body,text="Tuliskan alasan agar riwayat kunjungan dapat ditinjau kembali (3–1000 karakter).",
                  wraplength=460).pack(anchor="w",pady=10)
        self.reason = tk.Text(body,height=4,wrap="word",font=("Segoe UI",11))
        self.reason.pack(fill="both",expand=True)
        self.error = ttk.Label(body,style="Error.TLabel")
        self.error.pack(anchor="w",pady=6)
        actions = ttk.Frame(body)
        actions.pack(fill="x")
        ttk.Button(actions,text="Kembali",command=self.destroy).pack(side="left")
        def save():
            value = self.reason.get("1.0","end-1c").strip()
            if not 3 <= len(value) <= 1000:
                self.error.configure(text="Alasan wajib diisi, 3 sampai 1000 karakter.")
                return
            self.destroy()
            on_save(value)
        self.save_button = ttk.Button(actions,text="Simpan alasan",style="Primary.TButton",command=save)
        self.save_button.pack(side="right")
        self.reason.focus_set()
        self.bind("<Escape>",lambda e:self.destroy())


class HistoryEditDialog(tk.Toplevel):
    def __init__(self,parent,api,row,on_saved):
        super().__init__(parent)
        self.row,self.on_saved = row,on_saved
        self.jenis = "kunjungan" if row.get("jenis") == "kunjungan" else "layanan"
        self.entity_id = row["id_reservasi"] if self.jenis == "kunjungan" else row["id_penugasan"]
        self.title("Koreksi riwayat dan jejak perubahan")
        self.geometry("740x740")
        self.minsize(640,650)
        self.transient(parent.winfo_toplevel())
        tabs = ttk.Notebook(self)
        tabs.pack(fill="both",expand=True,padx=12,pady=12)
        self.page = ApiPage(tabs,api)
        audit_page = ApiPage(tabs,api)
        tabs.add(self.page,text="Koreksi riwayat")
        tabs.add(audit_page,text="Jejak perubahan")
        ttk.Label(self.page,text=f"{row['nama_lengkap']} | {row.get('nama_layanan') or '-'}",style="CardTitle.TLabel",wraplength=630).pack(anchor="w")
        ttk.Label(self.page,text=f"Versi {row.get('edit_version',0)}. Koreksi dicatat atas akun owner yang sedang masuk.",wraplength=620).pack(anchor="w",pady=8)
        self.fields = {}
        form = ttk.Frame(self.page)
        form.pack(fill="x")
        form.columnconfigure(1,weight=1)
        if self.jenis == "layanan":
            items = (("harga_disepakati","Nilai layanan (angka, contoh 350000)",row["harga_disepakati"]),
                     ("komisi_tercatat","Komisi tercatat (angka)",row["komisi_tercatat"]),
                     ("waktu_selesai","Selesai WIB (YYYY-MM-DD HH:MM:SS)",str(row["waktu_selesai"]).replace("T"," ")[:19]),
                     ("rating_customer","Rating 1–5 (boleh kosong)",row.get("rating_customer") or ""))
            for i,(key,label,value) in enumerate(items):
                ttk.Label(form,text=label).grid(row=i,column=0,sticky="w",pady=7,padx=(0,12))
                entry = ttk.Entry(form)
                entry.insert(0,str(value))
                entry.grid(row=i,column=1,sticky="ew",pady=7)
                self.fields[key] = entry
            ttk.Label(self.page,text="Feedback (maksimal 1000 karakter)").pack(anchor="w",pady=(8,4))
            self.feedback = tk.Text(self.page,height=3,wrap="word",font=("Segoe UI",11))
            self.feedback.insert("1.0",row.get("feedback") or "")
            self.feedback.pack(fill="x")
            note = "Koreksi nominal memperbarui laporan dan komisi. Pengembalian uang/transfer tetap dilakukan terpisah."
        else:
            ttk.Label(form,text="Status kunjungan").grid(row=0,column=0,sticky="w",padx=(0,12))
            self.status = ttk.Combobox(form,values=("Tidak terlayani","Batal"),state="readonly")
            self.status.set("Tidak terlayani" if row.get("unhandled") else "Batal")
            self.status.grid(row=0,column=1,sticky="ew")
            ttk.Label(self.page,text="Alasan kunjungan batal/tidak terlayani").pack(anchor="w",pady=(12,4))
            self.feedback = tk.Text(self.page,height=4,wrap="word",font=("Segoe UI",11))
            self.feedback.insert("1.0",row.get("alasan_tidak_terlayani") or "")
            self.feedback.pack(fill="x")
            note = "Identitas customer dan waktu kejadian tetap disimpan pada riwayat."
        ttk.Label(self.page,text=note,style="Muted.TLabel",wraplength=620).pack(anchor="w",pady=8)
        ttk.Label(self.page,text="Alasan koreksi (wajib, 3–1000 karakter)").pack(anchor="w")
        self.reason = tk.Text(self.page,height=2,wrap="word",font=("Segoe UI",11))
        self.reason.pack(fill="x",pady=6)
        self.save_button = ttk.Button(self.page,text="Simpan koreksi",style="Primary.TButton",command=self.save)
        self.save_button.pack(anchor="e",pady=8)
        audit = tk.Text(audit_page,wrap="word",font=("Segoe UI",11),state="disabled")
        audit.pack(fill="both",expand=True)
        def loaded(rows):
            labels = {"harga_disepakati":"Nilai layanan","komisi_tercatat":"Komisi","rating_customer":"Rating",
                      "feedback":"Feedback","waktu_selesai":"Selesai WIB","unhandled":"Tidak terlayani",
                      "alasan_tidak_terlayani":"Alasan kunjungan"}
            lines = []
            for edit in rows:
                lines += [f"{str(edit['waktu_edit']).replace('T',' ')[:19]} WIB | {edit['username']}",f"Alasan koreksi: {edit['alasan']}"]
                for key,label in labels.items():
                    before,after = edit["sebelum"].get(key),edit["sesudah"].get(key)
                    if before != after:
                        display = lambda value:rupiah(value) if key in ("harga_disepakati","komisi_tercatat") else ("Ya" if value else "Tidak") if key == "unhandled" else str(value or "(kosong)")
                        lines += [f"{label}",f"  Sebelum: {display(before)}",f"  Sesudah: {display(after)}"]
                lines += ["", "------------------------------", ""]
            audit.configure(state="normal")
            audit.insert("1.0","\n".join(lines) if rows else "Belum pernah diedit.")
            audit.configure(state="disabled")
        audit_page.request("GET",f"/history/{self.jenis}/{self.entity_id}/edits",loaded)

    def save(self):
        if self.page.busy:
            return
        try:
            body = {"version":self.row.get("edit_version",0),"alasan":self.reason.get("1.0","end-1c").strip()}
            if not 3 <= len(body["alasan"]) <= 1000:
                raise ValueError("Alasan koreksi wajib diisi, 3 sampai 1000 karakter.")
            text = self.feedback.get("1.0","end-1c").strip()
            if self.jenis == "layanan":
                body.update({key:entry.get().strip() for key,entry in self.fields.items()})
                body["waktu_selesai"] = datetime.strptime(body["waktu_selesai"],"%Y-%m-%d %H:%M:%S").isoformat()
                body["rating_customer"] = int(body["rating_customer"]) if body["rating_customer"] else None
                body["feedback"] = text or None
            else:
                body.update(unhandled=self.status.get() == "Tidak terlayani",alasan_tidak_terlayani=text)
        except ValueError as error:
            self.page.message.configure(text=str(error),style="Error.TLabel")
            return
        def saved(_):
            self.destroy()
            self.on_saved()
        self.page.request("PUT",f"/history/{self.jenis}/{self.entity_id}",saved,json=body)
