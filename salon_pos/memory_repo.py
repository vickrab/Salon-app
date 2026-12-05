"""Repository in-memory (test/demo). Meniru perilaku trigger DB."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from threading import Lock, RLock

from .errors import Conflict, Invalid, NotFound
from .repository import SalonRepository, validate_assignment_context, normalize_customer, validate_leave

EPOCH = datetime(1970, 1, 1)


def salon_now():
    return datetime.now(timezone(timedelta(hours=7))).replace(tzinfo=None)


class MemoryRepository(SalonRepository):
    def __init__(self):
        self.karyawan, self.layanan, self.skills = {}, {}, {}  # skills: {id_karyawan: {id_skill: level}}
        self.customers, self.transaksi, self.tugas, self.reservasi = {}, {}, {}, {}
        self._seq = {"c": 0, "t": 0, "p": 0, "r": 0}
        self.users, self.sessions = {}, {}
        self._accounts_lock = Lock()
        self._live_lock = RLock()
        self.libur = []
        self.edits = []

    def history_edits(self, jenis, entity_id):
        return [r for r in reversed(self.edits) if r["jenis"] == jenis and r["entity_id"] == entity_id]

    def edit_history(self, jenis, entity_id, changes, version, username, alasan):
        from copy import deepcopy
        with self._live_lock:
            row = (self.tugas if jenis == "layanan" else self.reservasi).get(entity_id)
            if not row:
                raise NotFound("Riwayat tidak ditemukan")
            if row.get("edit_version",0) != version:
                raise Conflict("Riwayat sudah berubah. Muat ulang sebelum mengedit lagi.")
            if (jenis == "layanan" and row["status_tugas"] != "Selesai" or
                    jenis == "kunjungan" and row["status_antrean"] != "Batal"):
                raise Conflict("Hanya riwayat selesai atau batal yang dapat dikoreksi")
            before = deepcopy(row)
            row.update(changes,edit_version=version+1,edited_at=salon_now())
            if jenis == "layanan":
                staff = self.karyawan[row["id_karyawan"]]
                staff["akumulasi_nilai"] += row["harga_disepakati"]-before["harga_disepakati"]
                ratings = [j["rating_customer"] for j in self.tugas.values() if j["id_karyawan"] == row["id_karyawan"]
                           and j["status_tugas"] == "Selesai" and j["rating_customer"] is not None]
                staff["rating_rata_rata"] = round(sum(ratings)/len(ratings),2) if ratings else 0
                self._refresh_total(row["id_transaksi"])
            self.edits.append(dict(id_edit=len(self.edits)+1,jenis=jenis,entity_id=entity_id,username=username,alasan=alasan,
                                   sebelum=before,sesudah=deepcopy(row),waktu_edit=salon_now()))
            return dict(row)

    def live_cancel(self, id_transaksi, alasan):
        with self._live_lock:
            transaction = self.transaksi.get(id_transaksi)
            if not transaction:
                raise NotFound("Kunjungan tidak ditemukan")
            jobs = [j for j in self.tugas.values() if j["id_transaksi"] == id_transaksi]
            if transaction["status_pembayaran"] != "Belum Lunas" or not transaction.get("live"):
                raise Conflict("Hanya kunjungan Live yang belum dibayar dapat dibatalkan")
            if not jobs or any(j["status_tugas"] != "Proses" for j in jobs):
                raise Conflict("Kunjungan sudah diproses atau ditutup")
            for job in jobs:
                job["status_tugas"] = "Dibatalkan"
                self.karyawan[job["id_karyawan"]]["status_tersedia"] = True
            transaction.update(status_pembayaran="Batal",total_tagihan=0)
            booking = self.reservasi[transaction["id_reservasi"]]
            booking.update(status_antrean="Batal",unhandled=False,alasan_tidak_terlayani=alasan,ditutup_pada=salon_now())
            return dict(booking)

    def list_leave(self, id_karyawan):
        with self._live_lock:
            return sorted((dict(r) for r in self.libur if r["id_karyawan"] == id_karyawan),key=lambda r:r["tanggal"],reverse=True)

    def request_leave(self, id_karyawan, tanggal):
        with self._live_lock:
            if self.karyawan.get(id_karyawan,{}).get("role") not in ("Stylist","Therapist"):
                raise NotFound("Karyawan tidak ditemukan")
            now = salon_now()
            validate_leave(id_karyawan,tanggal,now.date(),[r for r in self.libur if r["tanggal"] == tanggal])
            row = dict(id_karyawan=id_karyawan,tanggal=tanggal,diajukan_pada=now)
            self.libur.append(row)
            return dict(row)

    def list_customers(self):
        return list(self.customers.values())

    def live_register(self, nama, no_hp, id_layanan, id_karyawan=None, unhandled=False, email=None, alasan=None, canceled=False, harga_diharapkan=None):
        from .assignment import Candidate, rank_candidates
        with self._live_lock:
            service = self.get_layanan(id_layanan)
            if not service:
                raise NotFound("Layanan tidak ditemukan")
            if not unhandled and harga_diharapkan is not None and service["harga_dasar"] != harga_diharapkan:
                raise Conflict("Harga layanan berubah. Klik Ubah data, lalu Cari staf kembali untuk melihat harga terbaru.")
            if not unhandled:
                candidates = rank_candidates([Candidate(**c) for c in self.get_candidates(id_layanan)])
                if not candidates or candidates[0].id_karyawan != id_karyawan:
                    raise Conflict("Ketersediaan/giliran berubah. Tekan Cancel lalu Confirm kembali.")
                manager = next((k for k in self.karyawan.values() if k["role"] == "Manager"), None)
                if not manager:
                    raise Invalid("Data manager belum tersedia")
            booking = self.create_booking(nama,no_hp,id_layanan,salon_now(),tipe="Walk-in",email=email)
            booking["unhandled"] = unhandled and not canceled
            if unhandled:
                booking.update(status_antrean="Batal",alasan_tidak_terlayani=alasan,ditutup_pada=salon_now())
                return booking
            job = self.create_penugasan(booking["id_customer"],manager["id_karyawan"],id_layanan,
                id_karyawan,service["harga_dasar"],booking["id_reservasi"])
            self.transaksi[job["id_transaksi"]].update(live=True,checkout_selesai=False)
            return job

    def live_pay(self, id_transaksi, metode):
        with self._live_lock:
            row = self.transaksi.get(id_transaksi)
            if not row:
                raise NotFound("Transaksi tidak ditemukan")
            if row["status_pembayaran"] != "Belum Lunas":
                raise Conflict("Pembayaran sudah dicatat atau dibatalkan")
            if not any(j["id_transaksi"] == id_transaksi and j["status_tugas"] != "Dibatalkan" for j in self.tugas.values()):
                raise Conflict("Tidak ada layanan untuk dibayar")
            row.update(status_pembayaran="Lunas",live=True,metode_pembayaran=metode,waktu_bayar=salon_now())
            return row

    def live_close(self, id_transaksi, reviews):
        with self._live_lock:
            transaction = self.transaksi.get(id_transaksi)
            if not transaction:
                raise NotFound("Transaksi tidak ditemukan")
            if transaction["status_pembayaran"] != "Lunas" or transaction.get("checkout_selesai"):
                raise Conflict("Bayar terlebih dahulu atau kunjungan sudah ditutup")
            jobs = [j for j in self.tugas.values() if j["id_transaksi"] == id_transaksi and j["status_tugas"] != "Dibatalkan"]
            if {j["id_penugasan"] for j in jobs} != set(reviews):
                raise Invalid("Feedback harus sesuai semua layanan pada transaksi")
            for job in jobs:
                review = reviews[job["id_penugasan"]]
                if job["status_tugas"] == "Proses":
                    self._complete(job["id_penugasan"], review["rating"])
                elif job["rating_customer"] is None and review["rating"] is not None:
                    self.rate_job(job["id_penugasan"],review["rating"])
                job["feedback"] = review["feedback"]
            transaction["checkout_selesai"] = True
            if transaction["id_reservasi"] in self.reservasi:
                self.reservasi[transaction["id_reservasi"]]["status_antrean"] = "Selesai"
            return {"id_transaksi": id_transaksi, "status": "Selesai"}

    def update_employee_account(self, employee_id, username, password_hash):
        with self._accounts_lock:
            user = next((u for u in self.users.values() if u["id_karyawan"] == employee_id
                         and u["role"] in ("employee", "manager")), None)
            if not user:
                raise NotFound("Akun karyawan tidak ditemukan")
            if username in self.users and self.users[username]["id_user"] != user["id_user"]:
                raise Conflict("Username sudah digunakan")
            del self.users[user["username"]]
            user["username"] = username
            if password_hash:
                user["password_hash"] = password_hash
            self.users[username] = user
            self.sessions = {k:v for k,v in self.sessions.items() if v["id_user"] != user["id_user"]}
            return next(u for u in self.list_users() if u["id_user"] == user["id_user"])

    def edit_service(self, service_id, body):
        with self._live_lock:
            if service_id not in self.layanan:
                raise NotFound("Layanan tidak ditemukan")
            self.layanan[service_id].update(body)
            return dict(self.layanan[service_id])

    def delete_record(self, kind, record_id):
        with self._live_lock:
            staff = kind == "staff"
            records = self.karyawan if staff else self.layanan
            key = "id_karyawan" if staff else "id_layanan"
            if record_id not in records:
                raise NotFound("Data tidak ditemukan")
            linked = any(r.get(key) == record_id or (staff and r.get("id_manager") == record_id)
                         for r in self.tugas.values())
            linked |= any(r.get(key) == record_id for r in (self.users.values() if staff else self.reservasi.values()))
            if staff:
                linked |= any(r["id_karyawan"] == record_id for r in self.libur)
                linked |= any(r.get("id_manager") == record_id for r in self.transaksi.values())
            if linked:
                raise Conflict("Tidak dapat dihapus karena masih terhubung dengan akun, jadwal, atau riwayat transaksi.")
            del records[record_id]
            if staff:
                self.skills.pop(record_id,None)
            return {"deleted":record_id}

    def create_staff(self, nama, kontak, role, persentase_komisi):
        with self._live_lock:
            employee_id = max(self.karyawan, default=0) + 1
            self.add_karyawan(employee_id, nama, role=role, komisi=persentase_komisi)
            self.karyawan[employee_id]["kontak"] = kontak
            return dict(self.karyawan[employee_id])

    def staff_skills(self, employee_id):
        if employee_id not in self.karyawan:
            raise NotFound("Karyawan tidak ditemukan")
        return dict(self.skills[employee_id])

    def save_staff_skills(self, employee_id, skills):
        with self._live_lock:
            self.staff_skills(employee_id)
            self.skills[employee_id] = dict(skills)
            return dict(skills)

    def list_users(self):
        return [{k: u[k] for k in ("id_user", "username", "role", "id_karyawan")} for u in self.users.values()]

    def create_user(self, username, password_hash, role, id_karyawan=None, *, first_owner=False):
        with self._accounts_lock:
            if first_owner and any(u["role"] == "owner" for u in self.users.values()):
                raise Conflict("Akun owner sudah ada. Silakan login.")
            if username in self.users or (id_karyawan is not None and any(
                    u["id_karyawan"] == id_karyawan for u in self.users.values())):
                raise Conflict("Username atau akun karyawan sudah digunakan")
            user = dict(id_user=len(self.users) + 1, username=username, password_hash=password_hash,
                        role=role, id_karyawan=id_karyawan)
            self.users[username] = user
            return next(u for u in self.list_users() if u["username"] == username)

    def get_user(self, username):
        return self.users.get(username)

    def create_session(self, token_hash, id_user, expires_at):
        self.sessions = {k: s for k, s in self.sessions.items() if s["expires_at"] > datetime.now(timezone.utc)}
        self.sessions[token_hash] = dict(id_user=id_user, expires_at=expires_at)

    def session_user(self, token_hash):
        session = self.sessions.get(token_hash)
        if session and session["expires_at"] > datetime.now(timezone.utc):
            return next((u for u in self.list_users() if u["id_user"] == session["id_user"]), None)

    def delete_session(self, token_hash):
        self.sessions.pop(token_hash, None)

    def _next(self, k):
        self._seq[k] += 1
        return self._seq[k]

    # --- helper seeding ---
    def add_karyawan(self, id_, nama, role="Stylist", akumulasi=0.0, komisi=30.0, skills=None, last=EPOCH):
        self.karyawan[id_] = dict(id_karyawan=id_, nama=nama, role=role, status_tersedia=True,
                                  akumulasi_nilai=Decimal(str(akumulasi)), persentase_komisi=Decimal(str(komisi)),
                                  rating_rata_rata=0.0, last_assigned_at=last)
        self.skills[id_] = dict(skills or {})

    def add_layanan(self, id_, nama, id_skill, harga=100000):
        self.layanan[id_] = dict(id_layanan=id_, nama_layanan=nama, id_skill_dibutuhkan=id_skill,
                                 harga_dasar=Decimal(str(harga)), kategori="Umum", estimasi_durasi_menit=30)

    # --- interface ---
    def list_layanan(self): return list(self.layanan.values())
    def get_layanan(self, i): return self.layanan.get(i)
    def list_skills(self):
        with self._live_lock:
            ids = {skill for skills in self.skills.values() for skill in skills}
            ids.update(r["id_skill_dibutuhkan"] for r in self.layanan.values())
            return [dict(id_skill=i,nama_skill=f"Skill {i}",jumlah_karyawan=sum(
                i in skills and self.karyawan[staff]["role"] in ("Stylist","Therapist") for staff,skills in self.skills.items())) for i in sorted(ids)]

    def create_layanan(self, nama_layanan, kategori, id_skill_dibutuhkan, harga_dasar, estimasi_durasi_menit):
        with self._live_lock:
            if not any(s["id_skill"] == id_skill_dibutuhkan for s in self.list_skills()):
                raise Invalid("Keahlian tidak ditemukan. Muat ulang daftar keahlian.")
            i = max(self.layanan,default=0)+1
            self.layanan[i] = dict(id_layanan=i,nama_layanan=nama_layanan,kategori=kategori,
                id_skill_dibutuhkan=id_skill_dibutuhkan,harga_dasar=harga_dasar,estimasi_durasi_menit=estimasi_durasi_menit)
            return dict(self.layanan[i])

    def update_harga(self, id_layanan, harga_dasar):
        with self._live_lock:
            row = self.get_layanan(id_layanan)
            if not row:
                raise NotFound("Layanan tidak ditemukan. Muat ulang daftar layanan.")
            row["harga_dasar"] = harga_dasar
            return dict(row)
    def list_karyawan(self):
        return [dict(k, kontak=k.get("kontak", ""), skills=", ".join(
            f"Skill {s} ({level})" for s, level in self.skills[k["id_karyawan"]].items()))
            for k in self.karyawan.values()]

    def find_or_create_customer(self, nama, no_hp, email=None):
        nama,no_hp,email = normalize_customer(nama,no_hp,email)
        with self._live_lock:
            for c in self.customers.values():
                old_name,old_phone,old_email = normalize_customer(c["nama_lengkap"],c["no_hp"],c.get("email"))
                if (old_name.lower(),old_phone,old_email) == (nama.lower(),no_hp,email):
                    return c
            i = self._next("c")
            self.customers[i] = dict(id_customer=i,nama_lengkap=nama,no_hp=no_hp,email=email)
            return self.customers[i]

    def get_candidates(self, id_layanan):
        skill = self.layanan[id_layanan]["id_skill_dibutuhkan"]
        return [dict(id_karyawan=k["id_karyawan"], nama=k["nama"], akumulasi_nilai=k["akumulasi_nilai"],
                     last_assigned_at=k["last_assigned_at"], rating_rata_rata=k["rating_rata_rata"],
                     level_keahlian=self.skills[k["id_karyawan"]][skill])
                for k in self.karyawan.values()
                if k["status_tersedia"] and k["role"] in ("Stylist", "Therapist")
                and not any(r["id_karyawan"] == k["id_karyawan"] and r["tanggal"] == salon_now().date() for r in self.libur)
                and skill in self.skills[k["id_karyawan"]]]

    def _refresh_total(self, id_t):
        self.transaksi[id_t]["total_tagihan"] = sum(
            p["harga_disepakati"] for p in self.tugas.values()
            if p["id_transaksi"] == id_t and p["status_tugas"] != "Dibatalkan")

    def create_penugasan(self, id_customer, id_manager, id_layanan, id_karyawan, harga,
                         id_reservasi=None, id_transaksi=None):
        transaction = self.transaksi.get(id_transaksi)
        if id_transaksi is not None and not transaction:
            raise NotFound("Transaksi tidak ditemukan")
        if transaction and id_reservasi is None:
            id_reservasi = transaction["id_reservasi"]
        booking = self.reservasi.get(id_reservasi)
        if id_reservasi is not None and not booking:
            raise NotFound("Reservasi tidak ditemukan")
        validate_assignment_context(booking, transaction, id_customer, id_layanan, id_reservasi)
        if self.karyawan.get(id_manager, {}).get("role") != "Manager":
            raise Invalid("Pilih owner/manager yang valid")
        if id_customer not in self.customers:
            raise NotFound("Customer tidak ditemukan")
        k = self.karyawan.get(id_karyawan)
        if not k:
            raise NotFound("Karyawan tidak ditemukan")
        if not k["status_tersedia"]:
            raise Conflict("Karyawan sedang sibuk")
        if any(r["id_karyawan"] == id_karyawan and r["tanggal"] == salon_now().date() for r in self.libur):
            raise Conflict("Karyawan sedang libur hari ini")
        if id_transaksi is None:
            id_transaksi = self._next("t")
            self.transaksi[id_transaksi] = dict(id_transaksi=id_transaksi, id_customer=id_customer,
                                                id_reservasi=id_reservasi, id_manager=id_manager,
                                                total_tagihan=0, metode_pembayaran=None,
                                                status_pembayaran="Belum Lunas", waktu_transaksi=salon_now(), waktu_bayar=None)
        elif id_transaksi not in self.transaksi:
            raise NotFound("Transaksi tidak ditemukan")
        i = self._next("p")
        self.tugas[i] = dict(id_penugasan=i, id_transaksi=id_transaksi, id_layanan=id_layanan,
                             id_karyawan=id_karyawan, harga_disepakati=harga, komisi_tercatat=0,
                             waktu_mulai=salon_now(), waktu_selesai=None,
                             status_tugas="Proses", rating_customer=None)
        k["status_tersedia"], k["last_assigned_at"] = False, salon_now()  # = trigger assign
        if id_reservasi in self.reservasi:
            self.reservasi[id_reservasi]["status_antrean"] = "Diproses"
            if not self.reservasi[id_reservasi].get("id_layanan"):
                self.reservasi[id_reservasi]["id_layanan"] = id_layanan
        self._refresh_total(id_transaksi)
        return self.tugas[i]

    def list_penugasan(self, status=None, id_karyawan=None, id_reservasi=None):
        rows = []
        for p in reversed(list(self.tugas.values())):
            t = self.transaksi[p["id_transaksi"]]
            if (status is not None and p["status_tugas"] != status or
                    id_karyawan is not None and p["id_karyawan"] != id_karyawan or
                    id_reservasi is not None and t["id_reservasi"] != id_reservasi):
                continue
            rows.append(dict(p, nama_layanan=self.layanan[p["id_layanan"]]["nama_layanan"],
                             nama_karyawan=self.karyawan[p["id_karyawan"]]["nama"],
                             nama_lengkap=self.customers[t["id_customer"]]["nama_lengkap"],
                             id_customer=t["id_customer"], live=t.get("live", False),
                             checkout_selesai=t.get("checkout_selesai", False),
                             metode_pembayaran=t["metode_pembayaran"], waktu_transaksi=t["waktu_transaksi"],
                             id_reservasi=t["id_reservasi"], status_pembayaran=t["status_pembayaran"],
                             total_tagihan=t["total_tagihan"], waktu_bayar=t["waktu_bayar"]))
        return rows

    def _get_proses(self, i):
        p = self.tugas.get(i)
        if not p:
            raise NotFound("Penugasan tidak ditemukan")
        if p["status_tugas"] != "Proses":
            raise Conflict(f"Penugasan sudah {p['status_tugas']}")
        return p

    def selesai(self, i, rating=None):
        job = self._get_proses(i)
        if self.transaksi[job["id_transaksi"]].get("live"):
            raise Conflict("Kunjungan Live diselesaikan melalui pembayaran dan feedback oleh owner/manager")
        return self._complete(i, rating)

    def _complete(self, i, rating=None):
        p = self._get_proses(i)
        k = self.karyawan[p["id_karyawan"]]
        p.update(status_tugas="Selesai", rating_customer=rating, waktu_selesai=salon_now(),
                 komisi_tercatat=(p["harga_disepakati"] * k["persentase_komisi"] / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        k["akumulasi_nilai"] += p["harga_disepakati"]
        k["status_tersedia"] = True
        if rating is not None:
            rs = [t["rating_customer"] for t in self.tugas.values()
                  if t["id_karyawan"] == k["id_karyawan"] and t["rating_customer"] is not None]
            k["rating_rata_rata"] = round(sum(rs) / len(rs), 2)
        return p

    def batal(self, i):
        p = self._get_proses(i)
        if self.transaksi[p["id_transaksi"]].get("live"):
            raise Conflict("Kunjungan Live diselesaikan melalui pembayaran dan feedback oleh owner/manager")
        p["status_tugas"] = "Dibatalkan"
        self.karyawan[p["id_karyawan"]]["status_tersedia"] = True
        self._refresh_total(p["id_transaksi"])
        if not any(j["id_transaksi"] == p["id_transaksi"] and j["status_tugas"] != "Dibatalkan" for j in self.tugas.values()):
            t = self.transaksi[p["id_transaksi"]]
            t["status_pembayaran"] = "Batal"
            if t["id_reservasi"] in self.reservasi:
                self.reservasi[t["id_reservasi"]].update(status_antrean="Batal",ditutup_pada=salon_now())
        return p

    def rate_job(self, id_penugasan, rating):
        job = self.tugas.get(id_penugasan)
        if not job:
            raise NotFound("Pekerjaan tidak ditemukan")
        if job["status_tugas"] != "Selesai" or job["rating_customer"] is not None:
            raise Conflict("Rating hanya dapat diberikan sekali untuk pekerjaan selesai")
        job["rating_customer"] = rating
        ratings = [j["rating_customer"] for j in self.tugas.values() if j["id_karyawan"] == job["id_karyawan"]
                   and j["status_tugas"] == "Selesai" and j["rating_customer"] is not None]
        self.karyawan[job["id_karyawan"]]["rating_rata_rata"] = round(sum(ratings) / len(ratings), 2)
        return job

    def bayar(self, id_transaksi, metode):
        t = self.transaksi.get(id_transaksi)
        if not t:
            raise NotFound("Transaksi tidak ditemukan")
        if t["status_pembayaran"] != "Belum Lunas":
            raise Conflict(f"Transaksi sudah {t['status_pembayaran']}")
        if any(p["id_transaksi"] == id_transaksi and p["status_tugas"] == "Proses" for p in self.tugas.values()):
            raise Conflict("Masih ada layanan yang belum selesai")
        if not any(p["id_transaksi"] == id_transaksi and p["status_tugas"] == "Selesai" for p in self.tugas.values()):
            raise Conflict("Tidak ada layanan selesai untuk dibayar")
        t.update(status_pembayaran="Lunas", metode_pembayaran=metode, waktu_bayar=salon_now())
        if t["id_reservasi"] in self.reservasi:
            self.reservasi[t["id_reservasi"]]["status_antrean"] = "Selesai"
        return t

    def list_reservasi(self, status=None):
        rows = [dict(r, nama_lengkap=self.customers[r["id_customer"]]["nama_lengkap"],
                     no_hp=self.customers[r["id_customer"]]["no_hp"],
                     email=self.customers[r["id_customer"]].get("email"),
                     nama_layanan=self.layanan.get(r.get("id_layanan"), {}).get("nama_layanan"))
                for r in self.reservasi.values() if status is None or r["status_antrean"] == status]
        return sorted(rows, key=lambda r: (r["waktu_booking"], r["id_reservasi"]))

    def get_reservasi(self, id_reservasi):
        return self.reservasi.get(id_reservasi)

    def create_booking(self, nama, no_hp, id_layanan, waktu_booking, catatan=None, tipe="Booking", token_hash=None, email=None):
        customer = self.find_or_create_customer(nama, no_hp, email)
        if any(r["id_customer"] == customer["id_customer"] and (r["waktu_booking"] == waktu_booking
               or tipe == "Walk-in" and r["tipe_kedatangan"] == "Walk-in")
               and r["status_antrean"] in ("Menunggu", "Diproses") for r in self.reservasi.values()):
            raise Conflict("Sudah ada booking aktif untuk customer pada waktu tersebut")
        row = self.create_reservasi(customer["id_customer"], waktu_booking, tipe, catatan)
        row["id_layanan"] = id_layanan
        row["token_hash"] = token_hash
        return row

    def cancel_booking(self, id_reservasi):
        row = self.reservasi.get(id_reservasi)
        if not row:
            raise NotFound("Reservasi tidak ditemukan")
        if row["status_antrean"] != "Menunggu":
            raise Conflict("Hanya antrean Menunggu yang dapat dibatalkan di sini")
        return self.update_reservasi(id_reservasi, "Batal")

    def create_reservasi(self, id_customer, waktu_booking, tipe, catatan=None):
        i = self._next("r")
        self.reservasi[i] = dict(id_reservasi=i, id_customer=id_customer, waktu_booking=waktu_booking,
                                 tipe_kedatangan=tipe, status_antrean="Menunggu", catatan_request=catatan)
        return self.reservasi[i]

    def update_reservasi(self, i, status):
        if i not in self.reservasi:
            raise NotFound("Reservasi tidak ditemukan")
        self.reservasi[i]["status_antrean"] = status
        if status == "Batal":
            self.reservasi[i]["ditutup_pada"] = salon_now()
        return self.reservasi[i]

    # --- laporan ---
    @staticmethod
    def _in(dt, start, end):
        return dt is not None and start <= dt.date() <= end

    def laporan_keuangan(self, start, end):
        ts = [t for t in self.transaksi.values()
              if t["status_pembayaran"] == "Lunas" and self._in(t.get("waktu_bayar") or t["waktu_transaksi"], start, end)]
        ids = {t["id_transaksi"] for t in ts}
        komisi = sum(p["komisi_tercatat"] for p in self.tugas.values()
                     if p["id_transaksi"] in ids and p["status_tugas"] == "Selesai")
        total = sum(t["total_tagihan"] for t in ts)
        return dict(jumlah_transaksi=len(ts), total_pendapatan=total,
                    total_komisi=komisi, pendapatan_bersih=total - komisi)

    def _selesai_range(self, start, end):
        return [p for p in self.tugas.values()
                if p["status_tugas"] == "Selesai" and self._in(p["waktu_selesai"], start, end)]

    def laporan_layanan(self, start, end):
        out = {}
        for p in self._selesai_range(start, end):
            r = out.setdefault(p["id_layanan"], dict(id_layanan=p["id_layanan"],
                               nama_layanan=self.layanan[p["id_layanan"]]["nama_layanan"],
                               jumlah=0, total_pendapatan=0))
            r["jumlah"] += 1
            r["total_pendapatan"] += p["harga_disepakati"]
        return sorted(out.values(), key=lambda r: -r["total_pendapatan"])

    def laporan_karyawan(self, start, end):
        rows = []
        ps = self._selesai_range(start, end)
        for k in self.karyawan.values():
            if k["role"] not in ("Stylist", "Therapist"):
                continue
            mine = [p for p in ps if p["id_karyawan"] == k["id_karyawan"]]
            rows.append(dict(id_karyawan=k["id_karyawan"], nama=k["nama"],
                             akumulasi_nilai=k["akumulasi_nilai"], rating_rata_rata=k["rating_rata_rata"],
                             jumlah_tugas=len(mine),
                             total_nilai=sum(p["harga_disepakati"] for p in mine),
                             total_komisi=sum(p["komisi_tercatat"] for p in mine)))
        return sorted(rows, key=lambda r: -r["total_nilai"])
