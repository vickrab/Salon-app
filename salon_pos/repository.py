from abc import ABC, abstractmethod
from contextlib import contextmanager
from datetime import date, timedelta
import os

from .errors import Conflict, NotFound


class SalonRepository(ABC):
    @abstractmethod
    def list_layanan(self): ...
    @abstractmethod
    def get_layanan(self, id_layanan): ...
    @abstractmethod
    def list_karyawan(self): ...
    @abstractmethod
    def find_or_create_customer(self, nama, no_hp): ...
    @abstractmethod
    def get_candidates(self, id_layanan): ...
    @abstractmethod
    def create_penugasan(self, id_customer, id_manager, id_layanan, id_karyawan,
                         harga, id_reservasi=None, id_transaksi=None): ...
    @abstractmethod
    def list_penugasan(self, status=None): ...
    @abstractmethod
    def selesai(self, id_penugasan, rating=None): ...
    @abstractmethod
    def batal(self, id_penugasan): ...
    @abstractmethod
    def bayar(self, id_transaksi, metode): ...
    @abstractmethod
    def list_reservasi(self, status=None): ...
    @abstractmethod
    def create_reservasi(self, id_customer, waktu_booking, tipe, catatan=None): ...
    @abstractmethod
    def update_reservasi(self, id_reservasi, status): ...
    @abstractmethod
    def laporan_keuangan(self, start, end): ...
    @abstractmethod
    def laporan_layanan(self, start, end): ...
    @abstractmethod
    def laporan_karyawan(self, start, end): ...


class PostgresRepository(SalonRepository):
    def __init__(self, dsn=None):
        self.dsn = dsn or os.environ["DATABASE_URL"]

    @contextmanager
    def _cur(self):
        import psycopg2
        from psycopg2.extras import RealDictCursor
        conn = psycopg2.connect(self.dsn)
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _all(self, sql, params=()):
        with self._cur() as c:
            c.execute(sql, params)
            return c.fetchall()

    def _one(self, sql, params=()):
        rows = self._all(sql, params)
        return rows[0] if rows else None

    @staticmethod
    def _range(start: date, end: date):
        return start, end + timedelta(days=1)

    # ---------- master ----------
    def list_layanan(self):
        return self._all("""SELECT l.*, s.nama_skill FROM layanan_salon l
                            JOIN skills s ON s.id_skill = l.id_skill_dibutuhkan ORDER BY l.id_layanan""")

    def get_layanan(self, id_layanan):
        return self._one("SELECT * FROM layanan_salon WHERE id_layanan=%s", (id_layanan,))

    def list_karyawan(self):
        return self._all("""SELECT id_karyawan, nama, role, status_tersedia, akumulasi_nilai,
                            persentase_komisi, rating_rata_rata, last_assigned_at
                            FROM karyawan ORDER BY id_karyawan""")

    def find_or_create_customer(self, nama, no_hp):
        row = self._one("SELECT * FROM customers WHERE no_hp=%s", (no_hp,))
        if row:
            return row
        return self._one("INSERT INTO customers (nama_lengkap, no_hp) VALUES (%s,%s) RETURNING *",
                         (nama, no_hp))

    # ---------- algoritma ----------
    def get_candidates(self, id_layanan):
        return self._all("""
            SELECT k.id_karyawan, k.nama, k.akumulasi_nilai, k.last_assigned_at,
                   ks.level_keahlian, k.rating_rata_rata
            FROM karyawan k
            JOIN karyawan_skills ks ON ks.id_karyawan = k.id_karyawan
            JOIN layanan_salon l ON l.id_skill_dibutuhkan = ks.id_skill
            WHERE l.id_layanan = %s AND k.status_tersedia = TRUE
              AND k.role IN ('Stylist','Therapist')""", (id_layanan,))

    # ---------- penugasan ----------
    def create_penugasan(self, id_customer, id_manager, id_layanan, id_karyawan,
                         harga, id_reservasi=None, id_transaksi=None):
        with self._cur() as c:
            c.execute("SELECT status_tersedia FROM karyawan WHERE id_karyawan=%s FOR UPDATE", (id_karyawan,))
            k = c.fetchone()
            if not k:
                raise NotFound("Karyawan tidak ditemukan")
            if not k["status_tersedia"]:
                raise Conflict("Karyawan sedang sibuk")
            if id_transaksi is None:
                c.execute("""INSERT INTO transaksi_header (id_customer, id_reservasi, id_manager)
                             VALUES (%s,%s,%s) RETURNING id_transaksi""",
                          (id_customer, id_reservasi, id_manager))
                id_transaksi = c.fetchone()["id_transaksi"]
            c.execute("""INSERT INTO detail_penugasan (id_transaksi, id_layanan, id_karyawan, harga_disepakati)
                         VALUES (%s,%s,%s,%s) RETURNING *""",
                      (id_transaksi, id_layanan, id_karyawan, harga))
            row = c.fetchone()
            if id_reservasi:
                c.execute("UPDATE reservasi_antrean SET status_antrean='Diproses' WHERE id_reservasi=%s",
                          (id_reservasi,))
            self._refresh_total(c, id_transaksi)
            return row

    @staticmethod
    def _refresh_total(c, id_transaksi):
        c.execute("""UPDATE transaksi_header SET total_tagihan = COALESCE((
                       SELECT SUM(harga_disepakati) FROM detail_penugasan
                       WHERE id_transaksi=%s AND status_tugas <> 'Dibatalkan'),0)
                     WHERE id_transaksi=%s""", (id_transaksi, id_transaksi))

    def list_penugasan(self, status=None):
        if status:
            return self._all("SELECT * FROM detail_penugasan WHERE status_tugas=%s ORDER BY id_penugasan", (status,))
        return self._all("SELECT * FROM detail_penugasan ORDER BY id_penugasan")

    def _finish(self, id_penugasan, new_status, rating=None):
        with self._cur() as c:
            c.execute("SELECT * FROM detail_penugasan WHERE id_penugasan=%s FOR UPDATE", (id_penugasan,))
            row = c.fetchone()
            if not row:
                raise NotFound("Penugasan tidak ditemukan")
            if row["status_tugas"] != "Proses":
                raise Conflict(f"Penugasan sudah {row['status_tugas']}")
            # komisi, akumulasi, rating, status karyawan dihitung oleh trigger DB
            c.execute("""UPDATE detail_penugasan SET status_tugas=%s, rating_customer=%s
                         WHERE id_penugasan=%s RETURNING *""", (new_status, rating, id_penugasan))
            out = c.fetchone()
            self._refresh_total(c, out["id_transaksi"])
            return out

    def selesai(self, id_penugasan, rating=None):
        return self._finish(id_penugasan, "Selesai", rating)

    def batal(self, id_penugasan):
        return self._finish(id_penugasan, "Dibatalkan")

    def bayar(self, id_transaksi, metode):
        with self._cur() as c:
            c.execute("SELECT * FROM transaksi_header WHERE id_transaksi=%s FOR UPDATE", (id_transaksi,))
            t = c.fetchone()
            if not t:
                raise NotFound("Transaksi tidak ditemukan")
            if t["status_pembayaran"] != "Belum Lunas":
                raise Conflict(f"Transaksi sudah {t['status_pembayaran']}")
            c.execute("SELECT COUNT(*) AS n FROM detail_penugasan WHERE id_transaksi=%s AND status_tugas='Proses'",
                      (id_transaksi,))
            if c.fetchone()["n"]:
                raise Conflict("Masih ada layanan yang belum selesai")
            c.execute("""UPDATE transaksi_header SET status_pembayaran='Lunas', metode_pembayaran=%s
                         WHERE id_transaksi=%s RETURNING *""", (metode, id_transaksi))
            out = c.fetchone()
            if t["id_reservasi"]:
                c.execute("UPDATE reservasi_antrean SET status_antrean='Selesai' WHERE id_reservasi=%s",
                          (t["id_reservasi"],))
            return out

    # ---------- reservasi ----------
    def list_reservasi(self, status=None):
        if status:
            return self._all("SELECT * FROM reservasi_antrean WHERE status_antrean=%s ORDER BY waktu_booking", (status,))
        return self._all("SELECT * FROM reservasi_antrean ORDER BY waktu_booking")

    def create_reservasi(self, id_customer, waktu_booking, tipe, catatan=None):
        return self._one("""INSERT INTO reservasi_antrean (id_customer, waktu_booking, tipe_kedatangan, catatan_request)
                            VALUES (%s,%s,%s,%s) RETURNING *""", (id_customer, waktu_booking, tipe, catatan))

    def update_reservasi(self, id_reservasi, status):
        row = self._one("UPDATE reservasi_antrean SET status_antrean=%s WHERE id_reservasi=%s RETURNING *",
                        (status, id_reservasi))
        if not row:
            raise NotFound("Reservasi tidak ditemukan")
        return row

    # ---------- laporan ----------
    def laporan_keuangan(self, start, end):
        a, b = self._range(start, end)
        r = self._one("""SELECT COUNT(*) AS jumlah_transaksi, COALESCE(SUM(total_tagihan),0) AS total_pendapatan
                         FROM transaksi_header WHERE status_pembayaran='Lunas'
                         AND waktu_transaksi >= %s AND waktu_transaksi < %s""", (a, b))
        k = self._one("""SELECT COALESCE(SUM(d.komisi_tercatat),0) AS total_komisi
                         FROM detail_penugasan d JOIN transaksi_header t USING (id_transaksi)
                         WHERE t.status_pembayaran='Lunas' AND d.status_tugas='Selesai'
                         AND t.waktu_transaksi >= %s AND t.waktu_transaksi < %s""", (a, b))
        r["total_komisi"] = k["total_komisi"]
        r["pendapatan_bersih"] = r["total_pendapatan"] - k["total_komisi"]
        return r

    def laporan_layanan(self, start, end):
        a, b = self._range(start, end)
        return self._all("""SELECT l.id_layanan, l.nama_layanan, COUNT(*) AS jumlah,
                                   SUM(d.harga_disepakati) AS total_pendapatan
                            FROM detail_penugasan d JOIN layanan_salon l USING (id_layanan)
                            WHERE d.status_tugas='Selesai' AND d.waktu_selesai >= %s AND d.waktu_selesai < %s
                            GROUP BY l.id_layanan, l.nama_layanan ORDER BY total_pendapatan DESC""", (a, b))

    def laporan_karyawan(self, start, end):
        a, b = self._range(start, end)
        return self._all("""SELECT k.id_karyawan, k.nama, k.akumulasi_nilai, k.rating_rata_rata,
                                   COUNT(d.id_penugasan) AS jumlah_tugas,
                                   COALESCE(SUM(d.harga_disepakati),0) AS total_nilai,
                                   COALESCE(SUM(d.komisi_tercatat),0) AS total_komisi
                            FROM karyawan k LEFT JOIN detail_penugasan d
                              ON d.id_karyawan = k.id_karyawan AND d.status_tugas='Selesai'
                             AND d.waktu_selesai >= %s AND d.waktu_selesai < %s
                            WHERE k.role IN ('Stylist','Therapist')
                            GROUP BY k.id_karyawan ORDER BY total_nilai DESC""", (a, b))
