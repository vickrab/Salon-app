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

    def booking(self, nama, no_hp, id_layanan, waktu_booking=None, catatan=None, tipe="Booking"):
        nama = nama.strip()
        no_hp = re.sub(r"[\s()-]", "", no_hp)
        if not nama or len(nama) > 100:
            raise Invalid("Nama wajib diisi, maksimal 100 karakter")
        if not re.fullmatch(r"(?:\+62|62|0)[0-9]{8,13}", no_hp):
            raise Invalid("Nomor HP harus berupa nomor Indonesia yang valid")
        # shortcut: legacy contacts are not merged; normalize old phone formats before production.
        no_hp = "+62" + (no_hp[1:] if no_hp.startswith("0") else no_hp.removeprefix("+")[2:])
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
        catatan = (catatan or "").strip() or None
        if catatan and len(catatan) > 1000:
            raise Invalid("Catatan maksimal 1000 karakter")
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
