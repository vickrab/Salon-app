"""Repository in-memory (test/demo). Meniru perilaku trigger DB."""
from datetime import datetime, timedelta

from .errors import Conflict, NotFound
from .repository import SalonRepository

EPOCH = datetime(1970, 1, 1)


class MemoryRepository(SalonRepository):
    def __init__(self):
        self.karyawan, self.layanan, self.skills = {}, {}, {}  # skills: {id_karyawan: {id_skill: level}}
        self.customers, self.transaksi, self.tugas, self.reservasi = {}, {}, {}, {}
        self._seq = {"c": 0, "t": 0, "p": 0, "r": 0}

    def _next(self, k):
        self._seq[k] += 1
        return self._seq[k]

    # --- helper seeding ---
    def add_karyawan(self, id_, nama, role="Stylist", akumulasi=0.0, komisi=30.0, skills=None, last=EPOCH):
        self.karyawan[id_] = dict(id_karyawan=id_, nama=nama, role=role, status_tersedia=True,
                                  akumulasi_nilai=akumulasi, persentase_komisi=komisi,
                                  rating_rata_rata=0.0, last_assigned_at=last)
        self.skills[id_] = dict(skills or {})

    def add_layanan(self, id_, nama, id_skill, harga=100000):
        self.layanan[id_] = dict(id_layanan=id_, nama_layanan=nama, id_skill_dibutuhkan=id_skill,
                                 harga_dasar=harga, kategori="Umum", estimasi_durasi_menit=30)

    # --- interface ---
    def list_layanan(self): return list(self.layanan.values())
    def get_layanan(self, i): return self.layanan.get(i)
    def list_karyawan(self): return list(self.karyawan.values())

    def find_or_create_customer(self, nama, no_hp):
        for c in self.customers.values():
            if c["no_hp"] == no_hp:
                return c
        i = self._next("c")
        self.customers[i] = dict(id_customer=i, nama_lengkap=nama, no_hp=no_hp)
        return self.customers[i]

    def get_candidates(self, id_layanan):
        skill = self.layanan[id_layanan]["id_skill_dibutuhkan"]
        return [dict(id_karyawan=k["id_karyawan"], nama=k["nama"], akumulasi_nilai=k["akumulasi_nilai"],
                     last_assigned_at=k["last_assigned_at"], rating_rata_rata=k["rating_rata_rata"],
                     level_keahlian=self.skills[k["id_karyawan"]][skill])
                for k in self.karyawan.values()
                if k["status_tersedia"] and k["role"] in ("Stylist", "Therapist")
                and skill in self.skills[k["id_karyawan"]]]

    def _refresh_total(self, id_t):
        self.transaksi[id_t]["total_tagihan"] = sum(
            p["harga_disepakati"] for p in self.tugas.values()
            if p["id_transaksi"] == id_t and p["status_tugas"] != "Dibatalkan")

    def create_penugasan(self, id_customer, id_manager, id_layanan, id_karyawan, harga,
                         id_reservasi=None, id_transaksi=None):
        k = self.karyawan.get(id_karyawan)
        if not k:
            raise NotFound("Karyawan tidak ditemukan")
        if not k["status_tersedia"]:
            raise Conflict("Karyawan sedang sibuk")
        if id_transaksi is None:
            id_transaksi = self._next("t")
            self.transaksi[id_transaksi] = dict(id_transaksi=id_transaksi, id_customer=id_customer,
                                                id_reservasi=id_reservasi, id_manager=id_manager,
                                                total_tagihan=0, metode_pembayaran=None,
                                                status_pembayaran="Belum Lunas", waktu_transaksi=datetime.now())
        elif id_transaksi not in self.transaksi:
            raise NotFound("Transaksi tidak ditemukan")
        i = self._next("p")
        self.tugas[i] = dict(id_penugasan=i, id_transaksi=id_transaksi, id_layanan=id_layanan,
                             id_karyawan=id_karyawan, harga_disepakati=harga, komisi_tercatat=0,
                             waktu_mulai=datetime.now(), waktu_selesai=None,
                             status_tugas="Proses", rating_customer=None)
        k["status_tersedia"], k["last_assigned_at"] = False, datetime.now()  # = trigger assign
        if id_reservasi in self.reservasi:
            self.reservasi[id_reservasi]["status_antrean"] = "Diproses"
        self._refresh_total(id_transaksi)
        return self.tugas[i]

    def list_penugasan(self, status=None):
        return [p for p in self.tugas.values() if status is None or p["status_tugas"] == status]

    def _get_proses(self, i):
        p = self.tugas.get(i)
        if not p:
            raise NotFound("Penugasan tidak ditemukan")
        if p["status_tugas"] != "Proses":
            raise Conflict(f"Penugasan sudah {p['status_tugas']}")
        return p

    def selesai(self, i, rating=None):
        p = self._get_proses(i)
        k = self.karyawan[p["id_karyawan"]]
        p.update(status_tugas="Selesai", rating_customer=rating, waktu_selesai=datetime.now(),
                 komisi_tercatat=p["harga_disepakati"] * k["persentase_komisi"] / 100)
        k["akumulasi_nilai"] += p["harga_disepakati"]
        k["status_tersedia"] = True
        if rating is not None:
            rs = [t["rating_customer"] for t in self.tugas.values()
                  if t["id_karyawan"] == k["id_karyawan"] and t["rating_customer"] is not None]
            k["rating_rata_rata"] = round(sum(rs) / len(rs), 2)
        return p

    def batal(self, i):
        p = self._get_proses(i)
        p["status_tugas"] = "Dibatalkan"
        self.karyawan[p["id_karyawan"]]["status_tersedia"] = True
        self._refresh_total(p["id_transaksi"])
        return p

    def bayar(self, id_transaksi, metode):
        t = self.transaksi.get(id_transaksi)
        if not t:
            raise NotFound("Transaksi tidak ditemukan")
        if t["status_pembayaran"] != "Belum Lunas":
            raise Conflict(f"Transaksi sudah {t['status_pembayaran']}")
        if any(p["id_transaksi"] == id_transaksi and p["status_tugas"] == "Proses" for p in self.tugas.values()):
            raise Conflict("Masih ada layanan yang belum selesai")
        t.update(status_pembayaran="Lunas", metode_pembayaran=metode)
        if t["id_reservasi"] in self.reservasi:
            self.reservasi[t["id_reservasi"]]["status_antrean"] = "Selesai"
        return t

    def list_reservasi(self, status=None):
        return [r for r in self.reservasi.values() if status is None or r["status_antrean"] == status]

    def create_reservasi(self, id_customer, waktu_booking, tipe, catatan=None):
        i = self._next("r")
        self.reservasi[i] = dict(id_reservasi=i, id_customer=id_customer, waktu_booking=waktu_booking,
                                 tipe_kedatangan=tipe, status_antrean="Menunggu", catatan_request=catatan)
        return self.reservasi[i]

    def update_reservasi(self, i, status):
        if i not in self.reservasi:
            raise NotFound("Reservasi tidak ditemukan")
        self.reservasi[i]["status_antrean"] = status
        return self.reservasi[i]

    # --- laporan ---
    @staticmethod
    def _in(dt, start, end):
        return dt is not None and start <= dt.date() <= end

    def laporan_keuangan(self, start, end):
        ts = [t for t in self.transaksi.values()
              if t["status_pembayaran"] == "Lunas" and self._in(t["waktu_transaksi"], start, end)]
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
