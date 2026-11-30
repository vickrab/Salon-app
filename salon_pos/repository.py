from abc import ABC, abstractmethod
from contextlib import contextmanager
from datetime import date, timedelta
import os

from .errors import Conflict, Invalid, NotFound


def validate_assignment_context(booking, transaction, id_customer, id_layanan, id_reservasi):
    if transaction:
        if transaction["status_pembayaran"] != "Belum Lunas":
            raise Conflict("Transaksi sudah ditutup")
        if transaction["id_customer"] != id_customer or transaction["id_reservasi"] != id_reservasi:
            raise Invalid("Customer/reservasi tidak sesuai transaksi")
    if booking:
        expected = "Diproses" if transaction else "Menunggu"
        if booking["status_antrean"] != expected:
            raise Conflict("Reservasi sudah diproses atau ditutup")
        if booking["id_customer"] != id_customer:
            raise Invalid("Customer tidak sesuai reservasi")
        if not transaction and booking.get("id_layanan") not in (None, id_layanan):
            raise Invalid("Layanan tidak sesuai reservasi")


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
    def list_penugasan(self, status=None, id_karyawan=None, id_reservasi=None): ...
    @abstractmethod
    def selesai(self, id_penugasan, rating=None): ...
    @abstractmethod
    def batal(self, id_penugasan): ...
    @abstractmethod
    def bayar(self, id_transaksi, metode): ...
    @abstractmethod
    def list_reservasi(self, status=None): ...
    @abstractmethod
    def get_reservasi(self, id_reservasi): ...
    @abstractmethod
    def create_reservasi(self, id_customer, waktu_booking, tipe, catatan=None): ...
    @abstractmethod
    def create_booking(self, nama, no_hp, id_layanan, waktu_booking, catatan=None, tipe="Booking", token_hash=None): ...
    @abstractmethod
    def cancel_booking(self, id_reservasi): ...
    @abstractmethod
    def rate_job(self, id_penugasan, rating): ...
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
                cur.execute("SET TIME ZONE 'Asia/Jakarta'")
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
        return self._all("""SELECT k.*, COALESCE((SELECT string_agg(s.nama_skill, ', ' ORDER BY s.nama_skill)
                            FROM karyawan_skills ks JOIN skills s USING (id_skill)
                            WHERE ks.id_karyawan=k.id_karyawan),'') AS skills
                            FROM karyawan k ORDER BY k.id_karyawan""")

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
            transaction = booking = None
            if id_transaksi is not None:
                c.execute("SELECT * FROM transaksi_header WHERE id_transaksi=%s FOR UPDATE", (id_transaksi,))
                transaction = c.fetchone()
                if not transaction:
                    raise NotFound("Transaksi tidak ditemukan")
                if id_reservasi is None:
                    id_reservasi = transaction["id_reservasi"]
            if id_reservasi is not None:
                c.execute("SELECT * FROM reservasi_antrean WHERE id_reservasi=%s FOR UPDATE", (id_reservasi,))
                booking = c.fetchone()
                if not booking:
                    raise NotFound("Reservasi tidak ditemukan")
            validate_assignment_context(booking, transaction, id_customer, id_layanan, id_reservasi)
            c.execute("SELECT id_karyawan FROM karyawan WHERE id_karyawan=%s AND role='Manager'", (id_manager,))
            if not c.fetchone():
                raise Invalid("Pilih owner/manager yang valid")
            c.execute("SELECT id_customer FROM customers WHERE id_customer=%s", (id_customer,))
            if not c.fetchone():
                raise NotFound("Customer tidak ditemukan")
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
                c.execute("UPDATE reservasi_antrean SET status_antrean='Diproses', id_layanan=COALESCE(id_layanan,%s) WHERE id_reservasi=%s",
                          (id_layanan, id_reservasi))
            self._refresh_total(c, id_transaksi)
            return row

    @staticmethod
    def _refresh_total(c, id_transaksi):
        c.execute("""UPDATE transaksi_header SET total_tagihan = COALESCE((
                       SELECT SUM(harga_disepakati) FROM detail_penugasan
                       WHERE id_transaksi=%s AND status_tugas <> 'Dibatalkan'),0)
                     WHERE id_transaksi=%s""", (id_transaksi, id_transaksi))

    def list_penugasan(self, status=None, id_karyawan=None, id_reservasi=None):
        sql = """SELECT d.*, l.nama_layanan, k.nama AS nama_karyawan, c.nama_lengkap,
                 t.id_reservasi, t.status_pembayaran, t.total_tagihan, t.waktu_bayar
                 FROM detail_penugasan d JOIN transaksi_header t USING (id_transaksi)
                 JOIN layanan_salon l USING (id_layanan) JOIN karyawan k ON k.id_karyawan=d.id_karyawan
                 JOIN customers c ON c.id_customer=t.id_customer WHERE TRUE"""
        params = []
        for field, value in (("d.status_tugas", status), ("d.id_karyawan", id_karyawan), ("t.id_reservasi", id_reservasi)):
            if value is not None:
                sql += f" AND {field}=%s"
                params.append(value)
        return self._all(sql + " ORDER BY d.id_penugasan DESC", params)

    def _finish(self, id_penugasan, new_status, rating=None):
        with self._cur() as c:
            c.execute("SELECT id_transaksi FROM detail_penugasan WHERE id_penugasan=%s", (id_penugasan,))
            job = c.fetchone()
            if not job:
                raise NotFound("Penugasan tidak ditemukan")
            c.execute("SELECT * FROM transaksi_header WHERE id_transaksi=%s FOR UPDATE", (job["id_transaksi"],))
            transaction = c.fetchone()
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
            c.execute("SELECT 1 FROM detail_penugasan WHERE id_transaksi=%s AND status_tugas<>'Dibatalkan'",
                      (out["id_transaksi"],))
            if not c.fetchone():
                c.execute("UPDATE transaksi_header SET status_pembayaran='Batal' WHERE id_transaksi=%s", (out["id_transaksi"],))
                if transaction["id_reservasi"]:
                    c.execute("UPDATE reservasi_antrean SET status_antrean='Batal' WHERE id_reservasi=%s", (transaction["id_reservasi"],))
            return out

    def selesai(self, id_penugasan, rating=None):
        return self._finish(id_penugasan, "Selesai", rating)

    def batal(self, id_penugasan):
        return self._finish(id_penugasan, "Dibatalkan")

    def rate_job(self, id_penugasan, rating):
        with self._cur() as c:
            c.execute("SELECT * FROM detail_penugasan WHERE id_penugasan=%s FOR UPDATE", (id_penugasan,))
            job = c.fetchone()
            if not job:
                raise NotFound("Pekerjaan tidak ditemukan")
            if job["status_tugas"] != "Selesai" or job["rating_customer"] is not None:
                raise Conflict("Rating hanya dapat diberikan sekali untuk pekerjaan selesai")
            c.execute("SELECT id_karyawan FROM karyawan WHERE id_karyawan=%s FOR UPDATE", (job["id_karyawan"],))
            c.execute("UPDATE detail_penugasan SET rating_customer=%s WHERE id_penugasan=%s RETURNING *", (rating, id_penugasan))
            row = c.fetchone()
            c.execute("""UPDATE karyawan SET rating_rata_rata=(SELECT AVG(rating_customer)
                         FROM detail_penugasan WHERE id_karyawan=%s AND status_tugas='Selesai')
                         WHERE id_karyawan=%s""", (job["id_karyawan"], job["id_karyawan"]))
            return row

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
            c.execute("SELECT 1 FROM detail_penugasan WHERE id_transaksi=%s AND status_tugas='Selesai'", (id_transaksi,))
            if not c.fetchone():
                raise Conflict("Tidak ada layanan selesai untuk dibayar")
            c.execute("""UPDATE transaksi_header SET status_pembayaran='Lunas', metode_pembayaran=%s, waktu_bayar=LOCALTIMESTAMP
                         WHERE id_transaksi=%s RETURNING *""", (metode, id_transaksi))
            out = c.fetchone()
            if t["id_reservasi"]:
                c.execute("UPDATE reservasi_antrean SET status_antrean='Selesai' WHERE id_reservasi=%s",
                          (t["id_reservasi"],))
            return out

    # ---------- reservasi ----------
    def get_reservasi(self, id_reservasi):
        return self._one("SELECT * FROM reservasi_antrean WHERE id_reservasi=%s", (id_reservasi,))

    def list_reservasi(self, status=None):
        sql = """SELECT r.*, c.nama_lengkap, c.no_hp, l.nama_layanan
                 FROM reservasi_antrean r JOIN customers c USING (id_customer)
                 LEFT JOIN layanan_salon l USING (id_layanan)"""
        if status:
            sql += " WHERE r.status_antrean=%s"
        return self._all(sql + " ORDER BY r.waktu_booking, r.id_reservasi", (status,) if status else ())

    def create_booking(self, nama, no_hp, id_layanan, waktu_booking, catatan=None, tipe="Booking", token_hash=None):
        with self._cur() as c:
            # Upsert locks the customer row, serializing simultaneous booking submissions.
            c.execute("""INSERT INTO customers (nama_lengkap, no_hp) VALUES (%s,%s)
                         ON CONFLICT (no_hp) DO UPDATE SET no_hp=EXCLUDED.no_hp
                         RETURNING id_customer""", (nama, no_hp))
            customer_id = c.fetchone()["id_customer"]
            c.execute("""SELECT id_reservasi FROM reservasi_antrean
                         WHERE id_customer=%s AND (waktu_booking=%s OR (%s='Walk-in' AND tipe_kedatangan='Walk-in'))
                         AND status_antrean IN ('Menunggu','Diproses')""", (customer_id, waktu_booking, tipe))
            if c.fetchone():
                raise Conflict("Sudah ada booking aktif untuk customer pada waktu tersebut")
            c.execute("""INSERT INTO reservasi_antrean
                         (id_customer, id_layanan, waktu_booking, tipe_kedatangan, catatan_request, token_hash)
                         VALUES (%s,%s,%s,%s,%s,%s) RETURNING *""",
                      (customer_id, id_layanan, waktu_booking, tipe, catatan, token_hash))
            return c.fetchone()

    def cancel_booking(self, id_reservasi):
        with self._cur() as c:
            c.execute("SELECT status_antrean FROM reservasi_antrean WHERE id_reservasi=%s FOR UPDATE",
                      (id_reservasi,))
            row = c.fetchone()
            if not row:
                raise NotFound("Reservasi tidak ditemukan")
            if row["status_antrean"] != "Menunggu":
                raise Conflict("Hanya antrean Menunggu yang dapat dibatalkan di sini")
            c.execute("UPDATE reservasi_antrean SET status_antrean='Batal' WHERE id_reservasi=%s RETURNING *",
                      (id_reservasi,))
            return c.fetchone()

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
                         AND COALESCE(waktu_bayar,waktu_transaksi) >= %s AND COALESCE(waktu_bayar,waktu_transaksi) < %s""", (a, b))
        k = self._one("""SELECT COALESCE(SUM(d.komisi_tercatat),0) AS total_komisi
                         FROM detail_penugasan d JOIN transaksi_header t USING (id_transaksi)
                         WHERE t.status_pembayaran='Lunas' AND d.status_tugas='Selesai'
                         AND COALESCE(t.waktu_bayar,t.waktu_transaksi) >= %s AND COALESCE(t.waktu_bayar,t.waktu_transaksi) < %s""", (a, b))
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
