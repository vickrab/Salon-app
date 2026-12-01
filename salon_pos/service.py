from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import hmac
import re
import secrets

from .assignment import Candidate, explain, rank_candidates
from .errors import Conflict, Invalid, NotFound
from .repository import SalonRepository

# shortcut: one salon timezone (UTC+07:00); configure per salon if other regions are added.
SALON_TZ = timezone(timedelta(hours=7))


class SalonService:
    def __init__(self, repo: SalonRepository):
        self.repo = repo

    def create_layanan(self, nama_layanan, kategori, id_skill_dibutuhkan, harga_dasar, estimasi_durasi_menit):
        nama_layanan,kategori = nama_layanan.strip(),kategori.strip()
        if not nama_layanan or not kategori:
            raise Invalid("Nama layanan dan kategori wajib diisi")
        return self.repo.create_layanan(nama_layanan,kategori,id_skill_dibutuhkan,harga_dasar,estimasi_durasi_menit)

    def live_input(self, nama, no_hp, id_layanan, email=None):
        # A missing number is NULL, never a shared placeholder customer.
        if no_hp and no_hp.strip():
            nama, no_hp, _ = self._customer_input(nama, no_hp, None)
        else:
            nama, no_hp = nama.strip(), None
            if not nama or len(nama) > 100:
                raise Invalid("Nama wajib diisi, maksimal 100 karakter")
        if not self.repo.get_layanan(id_layanan):
            raise NotFound("Layanan tidak ditemukan")
        email = (email or "").strip().lower() or None
        if email and (len(email) > 100 or not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", email)):
            raise Invalid("Email harus berupa alamat yang valid, maksimal 100 karakter")
        return nama, no_hp, email

    def live_preview(self, nama, no_hp, id_layanan, email=None):
        self.live_input(nama, no_hp, id_layanan, email)
        result = self.rekomendasi(id_layanan, limit=1)
        return {"layanan": self.repo.get_layanan(id_layanan), "karyawan": result["rekomendasi"]}

    def live_register(self, nama, no_hp, id_layanan, id_karyawan=None, unhandled=False, email=None, alasan=None, canceled=False, harga_diharapkan=None):
        nama, no_hp, email = self.live_input(nama,no_hp,id_layanan,email)
        if unhandled or canceled:
            alasan = self.history_reason(alasan)
        if not (unhandled or canceled) and id_karyawan is None:
            raise Invalid("Confirm rekomendasi karyawan terlebih dahulu")
        return self.repo.live_register(nama,no_hp,id_layanan,id_karyawan,unhandled or canceled,email=email,alasan=alasan,canceled=canceled,harga_diharapkan=harga_diharapkan)

    @staticmethod
    def history_reason(value):
        value = (value or "").strip()
        if not 3 <= len(value) <= 1000:
            raise Invalid("Alasan wajib diisi, 3 sampai 1000 karakter")
        return value

    def failed_visits(self):
        rows = []
        for visit in self.repo.list_reservasi():
            if visit["status_antrean"] != "Batal":
                continue
            rows.append(dict(visit,jenis="kunjungan",status_tugas="Tidak terlayani" if visit.get("unhandled") else "Batal",
                waktu_kejadian=visit.get("ditutup_pada") or visit["waktu_booking"]))
        return sorted(rows,key=lambda r:(r["waktu_kejadian"],r["id_reservasi"]),reverse=True)

    def edit_history(self, jenis, entity_id, body, username):
        reason = self.history_reason(body.pop("alasan"))
        version = body.pop("version")
        if jenis == "layanan":
            changes = body
            if changes["komisi_tercatat"] > changes["harga_disepakati"]:
                raise Invalid("Komisi tidak boleh lebih besar dari nilai layanan")
            feedback = (changes.get("feedback") or "").strip() or None
            changes["feedback"] = feedback
            stamp = changes["waktu_selesai"]
            changes["waktu_selesai"] = stamp.astimezone(SALON_TZ).replace(tzinfo=None) if stamp.tzinfo else stamp
            if changes["waktu_selesai"] > datetime.now(SALON_TZ).replace(tzinfo=None):
                raise Invalid("Tanggal selesai tidak boleh di masa depan")
        else:
            changes = dict(alasan_tidak_terlayani=self.history_reason(body["alasan_tidak_terlayani"]),
                           unhandled=body["unhandled"])
        return self.repo.edit_history(jenis,entity_id,changes,version,username,reason)

    def ongoing(self):
        groups = {}
        for job in self.repo.list_penugasan():
            if job["status_tugas"] == "Dibatalkan" or job["status_pembayaran"] == "Batal":
                continue
            if job["status_pembayaran"] == "Lunas" and (not job.get("live") or job.get("checkout_selesai")):
                continue
            row = groups.setdefault(job["id_transaksi"], {key: job[key] for key in
                ("id_transaksi","nama_lengkap","total_tagihan","status_pembayaran","metode_pembayaran")})
            row.setdefault("layanan", []).append(job)
        return list(groups.values())

    def live_pay(self, id_transaksi, metode):
        if metode not in ("QRIS", "Debit", "Tunai"):
            raise Invalid("Pilih QRIS, Debit, atau Cash")
        return self.repo.live_pay(id_transaksi,metode)

    def live_close(self, id_transaksi, reviews):
        cleaned = {}
        for r in reviews:
            if r["id_penugasan"] in cleaned:
                raise Invalid("Layanan tidak boleh diulang")
            rating = r.get("rating")
            if rating is not None and (isinstance(rating,bool) or not isinstance(rating,int) or not 1 <= rating <= 5):
                raise Invalid("Rating harus 1-5 atau kosong")
            feedback = (r.get("feedback") or "").strip() or None
            if feedback and len(feedback) > 1000:
                raise Invalid("Feedback maksimal 1000 karakter")
            cleaned[r["id_penugasan"]] = {"rating": rating,"feedback": feedback}
        return self.repo.live_close(id_transaksi,cleaned)

    def management(self, kind, query="", entity_id=None):
        if kind not in ("customers", "employees"):
            raise NotFound("Jenis data tidak ditemukan")
        customer = kind == "customers"
        key, name = ("id_customer","nama_lengkap") if customer else ("id_karyawan","nama")
        people = self.repo.list_customers() if customer else self.repo.list_karyawan()
        if entity_id is not None:
            if not any(p[key] == entity_id for p in people):
                raise NotFound("Nama tidak ditemukan")
            rows = [j for j in self.repo.list_penugasan() if j[key] == entity_id]
            if customer:
                failed = [r for r in self.failed_visits() if r["id_customer"] == entity_id]
                failed_ids = {r["id_reservasi"] for r in failed}
                rows = [r for r in rows if r.get("id_reservasi") not in failed_ids]
                rows += [dict(r,id_penugasan=f"K{r['id_reservasi']}",nama_karyawan="-",harga_disepakati=Decimal(0),
                    rating_customer=None,feedback=r.get("alasan_tidak_terlayani") or r.get("catatan_request"),
                    waktu_mulai=r["waktu_kejadian"]) for r in failed]
            return rows
        return [p for p in people if query.strip().casefold() in p[name].casefold()]

    def employee_monthly_income(self, employee_id, month=None):
        current = datetime.now(SALON_TZ).strftime("%Y-%m")
        month = current if month is None else month
        if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])",month) or not 1 <= int(month[:4]) <= 9998:
            raise Invalid("Bulan harus berformat YYYY-MM, tahun 0001 sampai 9998")
        employee = next((k for k in self.repo.list_karyawan() if k["id_karyawan"] == employee_id),None)
        if employee is None:
            raise NotFound("Karyawan tidak ditemukan")
        summaries, jobs = {}, []
        for job in self.repo.list_penugasan(id_karyawan=employee_id):
            if job["status_tugas"] != "Selesai" or job["waktu_selesai"] is None:
                continue
            timestamp = job["waktu_selesai"]
            timestamp = timestamp.replace(tzinfo=SALON_TZ) if timestamp.tzinfo is None else timestamp.astimezone(SALON_TZ)
            key = f"{timestamp.year:04d}-{timestamp.month:02d}"
            totals = summaries.setdefault(key,dict(bulan=key,jumlah_layanan=0,nilai_layanan=Decimal(0),
                komisi=Decimal(0),komisi_transaksi_lunas=Decimal(0)))
            totals["jumlah_layanan"] += 1
            totals["nilai_layanan"] += job["harga_disepakati"]
            totals["komisi"] += job["komisi_tercatat"]
            if job["status_pembayaran"] == "Lunas":
                totals["komisi_transaksi_lunas"] += job["komisi_tercatat"]
            if key == month:
                jobs.append(dict(job,waktu_selesai=timestamp))
        selected = summaries.get(month,dict(bulan=month,jumlah_layanan=0,nilai_layanan=Decimal(0),
            komisi=Decimal(0),komisi_transaksi_lunas=Decimal(0)))
        return dict(karyawan=employee,bulan=month,bulan_berjalan=current,
            ringkasan=selected,riwayat_bulanan=sorted(summaries.values(),key=lambda r:r["bulan"],reverse=True),
            pekerjaan=sorted(jobs,key=lambda r:(r["waktu_selesai"],r["id_penugasan"]),reverse=True))

    def dashboard(self, start=None, end=None):
        if start and end and start > end:
            raise Invalid("Tanggal awal harus sebelum tanggal akhir")
        def within(value):
            return value is not None and (start is None or value.date() >= start) and (end is None or value.date() <= end)
        jobs = self.repo.list_penugasan()
        payments, services, employees = {}, {}, {}
        for j in jobs:
            if j["status_pembayaran"] == "Lunas" and within(j["waktu_bayar"] or j["waktu_transaksi"]):
                payments[j["id_transaksi"]] = j
            if j["status_tugas"] != "Selesai" or not within(j["waktu_selesai"]):
                continue
            service = services.setdefault(j["id_layanan"], {"nama":j["nama_layanan"],"jumlah":0})
            service["jumlah"] += 1
            employee = employees.setdefault(j["id_karyawan"], {"id_karyawan":j["id_karyawan"],
                "nama":j["nama_karyawan"],"total":Decimal(0),"jumlah":0,"ratings":[]})
            employee["total"] += j["harga_disepakati"]
            employee["jumlah"] += 1
            if j["rating_customer"] is not None:
                employee["ratings"].append(j["rating_customer"])
        daily = {}
        for j in payments.values():
            day = (j["waktu_bayar"] or j["waktu_transaksi"]).date().isoformat()
            daily[day] = daily.get(day,Decimal(0)) + j["total_tagihan"]
        for k in self.repo.list_karyawan():
            if k["role"] in ("Stylist","Therapist"):
                employees.setdefault(k["id_karyawan"], {"id_karyawan":k["id_karyawan"],"nama":k["nama"],
                    "total":Decimal(0),"jumlah":0,"ratings":[]})
        for employee in employees.values():
            ratings = employee.pop("ratings")
            employee["rating"] = round(sum(ratings)/len(ratings),2) if ratings else None
        failed = [r for r in self.failed_visits() if within(r["waktu_kejadian"])]
        unhandled = sum(1 for r in failed if r.get("unhandled"))
        return {"pendapatan":sum(daily.values(),Decimal(0)),"transaksi":len(payments),"unhandled":unhandled,
            "kunjungan_gagal":failed,
            "harian":[{"tanggal":d,"total":v} for d,v in sorted(daily.items())],
            "layanan":sorted(services.values(),key=lambda r:-r["jumlah"]),
            "karyawan":sorted(employees.values(),key=lambda r:-r["total"])}

    # ---- rekomendasi ----
    def _ranked(self, id_layanan):
        if not self.repo.get_layanan(id_layanan):
            raise NotFound("Layanan tidak ditemukan")
        cands = [Candidate(**{k: r[k] for k in Candidate.__dataclass_fields__}) for r in
                 self.repo.get_candidates(id_layanan)]
        return rank_candidates(cands)

    def rekomendasi(self, id_layanan, limit=5):
        ranked = self._ranked(id_layanan)[:limit]
        items = [dict(id_karyawan=c.id_karyawan, nama=c.nama, akumulasi_nilai=c.akumulasi_nilai,
                      level_keahlian=c.level_keahlian, rating_rata_rata=c.rating_rata_rata,
                      alasan=explain(ranked, i)) for i, c in enumerate(ranked)]
        if not items:
            return dict(id_layanan=id_layanan, status="NO_CANDIDATE", rekomendasi=None, alternatif=[])
        return dict(id_layanan=id_layanan, status="OK", rekomendasi=items[0], alternatif=items[1:])

    # ---- penugasan ----
    def assign(self, id_customer, id_manager, id_layanan, harga_disepakati,
               id_karyawan=None, id_reservasi=None, id_transaksi=None):
        try:
            harga_disepakati = Decimal(str(harga_disepakati))
            if not harga_disepakati.is_finite() or not 0 < harga_disepakati <= Decimal('9999999999.99'):
                raise InvalidOperation
            if harga_disepakati != harga_disepakati.quantize(Decimal('0.01')):
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            raise Invalid("Harga harus positif, maksimal 9.999.999.999,99 dan 2 desimal")
        ranked = self._ranked(id_layanan)
        if not ranked:
            raise Conflict("NO_CANDIDATE: tidak ada karyawan tersedia dengan skill yang sesuai")
        args = dict(id_customer=id_customer, id_manager=id_manager, id_layanan=id_layanan,
                    harga=harga_disepakati, id_reservasi=id_reservasi, id_transaksi=id_transaksi)
        if id_karyawan is not None:  # override manager: tetap harus tersedia & punya skill
            if id_karyawan not in {c.id_karyawan for c in ranked}:
                raise Invalid("Karyawan tidak tersedia / tidak punya skill yang dibutuhkan")
            return self.repo.create_penugasan(id_karyawan=id_karyawan, **args)
        last = None
        for c in ranked:  # otomatis: jika kalah balapan, coba kandidat berikutnya
            try:
                return self.repo.create_penugasan(id_karyawan=c.id_karyawan, **args)
            except Conflict as e:
                last = e
        raise last

    def selesai(self, id_penugasan, rating=None):
        if rating is not None and not 1 <= rating <= 5:
            raise Invalid("rating harus 1-5")
        return self.repo.selesai(id_penugasan, rating)

    def batal(self, id_penugasan):
        return self.repo.batal(id_penugasan)

    def bayar(self, id_transaksi, metode):
        if metode not in ("Tunai", "QRIS", "Debit", "Transfer"):
            raise Invalid("metode harus Tunai/QRIS/Debit/Transfer")
        return self.repo.bayar(id_transaksi, metode)

    @staticmethod
    def _customer_input(nama, no_hp, catatan):
        nama = nama.strip()
        no_hp = re.sub(r"[\s()-]", "", no_hp)
        if not nama or len(nama) > 100:
            raise Invalid("Nama wajib diisi, maksimal 100 karakter")
        if not re.fullmatch(r"(?:\+62|62|0)[0-9]{8,13}", no_hp):
            raise Invalid("Nomor HP harus berupa nomor Indonesia yang valid")
        # shortcut: legacy contacts are not merged; normalize old phone formats before production.
        no_hp = "+62" + (no_hp[1:] if no_hp.startswith("0") else no_hp.removeprefix("+")[2:])
        catatan = (catatan or "").strip() or None
        if catatan and len(catatan) > 1000:
            raise Invalid("Catatan maksimal 1000 karakter")
        return nama, no_hp, catatan

    def arrival(self, nama, no_hp, catatan=None):
        nama, no_hp, catatan = self._customer_input(nama, no_hp, catatan)
        return self.repo.create_booking(nama, no_hp, None, datetime.now(SALON_TZ).replace(tzinfo=None),
                                        catatan, "Walk-in")

    def booking(self, nama, no_hp, id_layanan, waktu_booking=None, catatan=None, tipe="Booking"):
        nama, no_hp, catatan = self._customer_input(nama, no_hp, catatan)
        if not self.repo.get_layanan(id_layanan):
            raise NotFound("Layanan tidak ditemukan")
        if tipe not in ("Booking", "Walk-in"):
            raise Invalid("Tipe kedatangan tidak valid")
        if tipe == "Walk-in":
            waktu_booking = datetime.now(SALON_TZ)
        if waktu_booking is None:
            raise Invalid("Waktu booking wajib diisi")
        if waktu_booking.tzinfo is None:
            waktu_booking = waktu_booking.replace(tzinfo=SALON_TZ)
        waktu_booking = waktu_booking.astimezone(SALON_TZ)
        if tipe == "Booking" and waktu_booking <= datetime.now(SALON_TZ):
            raise Invalid("Waktu booking harus di masa mendatang (UTC+07:00)")
        token = secrets.token_urlsafe(24)
        row = self.repo.create_booking(nama, no_hp, id_layanan,
                                      waktu_booking.replace(tzinfo=None), catatan, tipe,
                                      hashlib.sha256(token.encode()).hexdigest())
        return dict(row, booking_token=token)

    def booking_status(self, id_reservasi, token):
        row = self.repo.get_reservasi(id_reservasi)
        if not row or not row.get("token_hash") or not hmac.compare_digest(
                row["token_hash"], hashlib.sha256(token.encode()).hexdigest()):
            raise NotFound("Booking atau kode akses tidak ditemukan")
        jobs = self.repo.list_penugasan(id_reservasi=id_reservasi)
        return dict(id_reservasi=id_reservasi, status_antrean=row["status_antrean"],
                    waktu_booking=row["waktu_booking"].replace(tzinfo=SALON_TZ),
                    layanan=self.repo.get_layanan(row["id_layanan"])["nama_layanan"],
                    pekerjaan=[{key: job[key] for key in ("id_penugasan", "nama_layanan", "nama_karyawan",
                               "status_tugas", "harga_disepakati", "status_pembayaran", "rating_customer")} for job in jobs])

    def rate_booking(self, id_reservasi, token, id_penugasan, rating):
        booking = self.booking_status(id_reservasi, token)
        if not any(j["id_penugasan"] == id_penugasan for j in booking["pekerjaan"]):
            raise NotFound("Pekerjaan tidak ditemukan")
        if not 1 <= rating <= 5:
            raise Invalid("Rating harus 1-5")
        self.repo.rate_job(id_penugasan, rating)
        return {"id_penugasan": id_penugasan, "rating_customer": rating}

    def assign_booking(self, id_reservasi, id_manager, harga, id_karyawan=None, id_layanan=None):
        row = self.repo.get_reservasi(id_reservasi)
        if not row:
            raise NotFound("Reservasi tidak ditemukan")
        layanan = row.get("id_layanan") or id_layanan
        if layanan is None:
            raise Invalid("Pilih layanan untuk reservasi lama ini")
        return self.assign(row["id_customer"], id_manager, layanan, harga, id_karyawan, id_reservasi)

    def employee_dashboard(self, id_karyawan):
        employee = next((k for k in self.repo.list_karyawan() if k["id_karyawan"] == id_karyawan
                         and k["role"] in ("Stylist", "Therapist")), None)
        if employee is None:
            raise NotFound("Karyawan tidak ditemukan")
        jobs = self.repo.list_penugasan(id_karyawan=id_karyawan)
        for job in jobs:
            job.pop("total_tagihan", None)
        completed = [j for j in jobs if j["status_tugas"] == "Selesai"]
        return dict(karyawan=employee, pekerjaan=jobs,
                    total_nilai=sum(j["harga_disepakati"] for j in completed),
                    total_komisi=sum(j["komisi_tercatat"] for j in completed),
                    komisi_transaksi_lunas=sum(j["komisi_tercatat"] for j in completed if j["status_pembayaran"] == "Lunas"))

    def employee_finish(self, id_karyawan, id_penugasan):
        if not any(j["id_penugasan"] == id_penugasan for j in self.repo.list_penugasan(id_karyawan=id_karyawan)):
            raise NotFound("Pekerjaan tidak ditemukan")
        return self.selesai(id_penugasan)

    def update_reservasi(self, id_reservasi, status):
        if status == "Batal":
            return self.repo.cancel_booking(id_reservasi)
        raise Invalid("Status antrean diperbarui otomatis melalui penugasan dan pembayaran")

    def laporan(self, jenis, start, end):
        if start > end:
            raise Invalid("start harus <= end")
        if end.year == 9999:
            raise Invalid("Tahun laporan maksimal 9998")
        return getattr(self.repo, f"laporan_{jenis}")(start, end)
