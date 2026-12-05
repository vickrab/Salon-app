from abc import ABC, abstractmethod
from contextlib import contextmanager
from datetime import date, timedelta
import os
import re
from decimal import Decimal

from .errors import Conflict, Invalid, NotFound

LEAVE_QUOTA = 2


def validate_leave(id_karyawan, tanggal, today, bookings):
    if tanggal < today + timedelta(days=7):
        raise Invalid("Libur harus diajukan minimal H-7 (7 hari sebelum tanggal libur).")
    if any(r["id_karyawan"] == id_karyawan for r in bookings):
        raise Conflict("Kamu sudah mengajukan libur pada tanggal ini. Pilih hari lain.")
    if len(bookings) >= LEAVE_QUOTA:
        raise Conflict("Dua karyawan sudah booking libur pada tanggal ini. Silakan ganti hari.")


def normalize_customer(nama, no_hp, email=None):
    phone = re.sub(r"[\s()-]", "", no_hp or "") or None
    if phone and re.fullmatch(r"(?:\+62|62|0)[0-9]{8,13}", phone):
        phone = "+62" + (phone[1:] if phone.startswith("0") else phone.removeprefix("+")[2:])
    return nama.strip(), phone, (email or "").strip().lower() or None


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
    def list_leave(self, id_karyawan): ...
    @abstractmethod
    def request_leave(self, id_karyawan, tanggal): ...
    @abstractmethod
    def live_register(self, nama, no_hp, id_layanan, id_karyawan=None, unhandled=False, email=None, alasan=None, canceled=False, harga_diharapkan=None): ...
    @abstractmethod
    def live_pay(self, id_transaksi, metode): ...
    @abstractmethod
    def live_close(self, id_transaksi, reviews): ...
    @abstractmethod
    def list_customers(self): ...

    @abstractmethod
    def history_edits(self, jenis, entity_id): ...
    @abstractmethod
    def edit_history(self, jenis, entity_id, changes, version, username, alasan): ...
    @abstractmethod
    def live_cancel(self, id_transaksi, alasan): ...

    def source_info(self):
        return {"mode":"demo", "database":"memori (data sementara)"}

    @abstractmethod
    def list_users(self): ...
    @abstractmethod
    def create_user(self, username, password_hash, role, id_karyawan=None, *, first_owner=False): ...
    @abstractmethod
    def get_user(self, username): ...
    @abstractmethod
    def create_session(self, token_hash, id_user, expires_at): ...
    @abstractmethod
    def session_user(self, token_hash): ...
    @abstractmethod
    def delete_session(self, token_hash): ...
    @abstractmethod
    def list_layanan(self): ...
    @abstractmethod
    def get_layanan(self, id_layanan): ...
    @abstractmethod
    def list_skills(self): ...
    @abstractmethod
    def create_layanan(self, nama_layanan, kategori, id_skill_dibutuhkan, harga_dasar, estimasi_durasi_menit): ...
    @abstractmethod
    def update_harga(self, id_layanan, harga_dasar): ...
    @abstractmethod
    def edit_service(self, service_id, body): ...
    @abstractmethod
    def delete_record(self, kind, record_id): ...
    @abstractmethod
    def create_staff(self, nama, kontak, role, persentase_komisi): ...
    @abstractmethod
    def staff_skills(self, employee_id): ...
    @abstractmethod
    def save_staff_skills(self, employee_id, skills): ...
    @abstractmethod
    def update_employee_account(self, employee_id, username, password_hash): ...
    @abstractmethod
    def list_karyawan(self): ...
    @abstractmethod
    def find_or_create_customer(self, nama, no_hp, email=None): ...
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
    def create_booking(self, nama, no_hp, id_layanan, waktu_booking, catatan=None, tipe="Booking", token_hash=None, email=None): ...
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

    def source_info(self):
        row = self._one("SELECT current_database() AS database, inet_server_port() AS port")
        return dict(row,mode="postgresql")

    def history_edits(self, jenis, entity_id):
        return self._all("SELECT * FROM history_edits WHERE jenis=%s AND entity_id=%s ORDER BY id_edit DESC",(jenis,entity_id))

    def edit_history(self, jenis, entity_id, changes, version, username, alasan):
        from psycopg2 import sql
        from psycopg2.extras import Json
        from fastapi.encoders import jsonable_encoder
        table = "detail_penugasan" if jenis == "layanan" else "reservasi_antrean"
        key = "id_penugasan" if jenis == "layanan" else "id_reservasi"
        with self._cur() as cur:
            if jenis == "layanan":
                cur.execute("SELECT id_transaksi FROM detail_penugasan WHERE id_penugasan=%s",(entity_id,))
                target = cur.fetchone()
                if not target:
                    raise NotFound("Riwayat tidak ditemukan")
                cur.execute("SELECT 1 FROM transaksi_header WHERE id_transaksi=%s FOR UPDATE",(target["id_transaksi"],))
            cur.execute(sql.SQL("SELECT * FROM {} WHERE {}=%s FOR UPDATE").format(sql.Identifier(table),sql.Identifier(key)),(entity_id,))
            before = cur.fetchone()
            if not before:
                raise NotFound("Riwayat tidak ditemukan")
            if before["edit_version"] != version:
                raise Conflict("Riwayat sudah berubah. Muat ulang sebelum mengedit lagi.")
            if jenis == "layanan":
                if before["status_tugas"] != "Selesai":
                    raise Conflict("Hanya layanan selesai yang dapat dikoreksi")
                cur.execute("SELECT 1 FROM karyawan WHERE id_karyawan=%s FOR UPDATE",(before["id_karyawan"],))
            elif before["status_antrean"] != "Batal":
                raise Conflict("Hanya riwayat batal/tidak terlayani yang dapat dikoreksi")
            assignments = sql.SQL(',').join(sql.SQL('{}=%s').format(sql.Identifier(k)) for k in changes)
            cur.execute(sql.SQL("UPDATE {} SET {},edit_version=edit_version+1,edited_at=LOCALTIMESTAMP WHERE {}=%s RETURNING *").format(
                sql.Identifier(table),assignments,sql.Identifier(key)),[*changes.values(),entity_id])
            after = cur.fetchone()
            if jenis == "layanan":
                self._refresh_total(cur,before["id_transaksi"])
                cur.execute("""UPDATE karyawan SET akumulasi_nilai=akumulasi_nilai+%s,
                    rating_rata_rata=COALESCE((SELECT AVG(rating_customer) FROM detail_penugasan
                        WHERE id_karyawan=%s AND status_tugas='Selesai'),0) WHERE id_karyawan=%s""",
                    (after["harga_disepakati"]-before["harga_disepakati"],before["id_karyawan"],before["id_karyawan"]))
            # JSON uses strings for money so the audit preserves exact decimal values.
            encode = lambda value:jsonable_encoder(value,custom_encoder={Decimal:str})
            cur.execute("""INSERT INTO history_edits(jenis,entity_id,username,alasan,sebelum,sesudah)
                VALUES (%s,%s,%s,%s,%s,%s)""",(jenis,entity_id,username,alasan,Json(encode(before)),Json(encode(after))))
            return after

    def live_cancel(self, id_transaksi, alasan):
        with self._cur() as cur:
            cur.execute("SELECT * FROM transaksi_header WHERE id_transaksi=%s FOR UPDATE",(id_transaksi,))
            transaction = cur.fetchone()
            if not transaction:
                raise NotFound("Kunjungan tidak ditemukan")
            if transaction["status_pembayaran"] != "Belum Lunas" or not transaction["live"]:
                raise Conflict("Hanya kunjungan Live yang belum dibayar dapat dibatalkan")
            cur.execute("SELECT * FROM detail_penugasan WHERE id_transaksi=%s ORDER BY id_karyawan FOR UPDATE",(id_transaksi,))
            jobs = cur.fetchall()
            if not jobs or any(j["status_tugas"] != "Proses" for j in jobs):
                raise Conflict("Kunjungan sudah diproses atau ditutup")
            for job in jobs:
                cur.execute("SELECT 1 FROM karyawan WHERE id_karyawan=%s FOR UPDATE",(job["id_karyawan"],))
                cur.execute("UPDATE detail_penugasan SET status_tugas='Dibatalkan' WHERE id_penugasan=%s",(job["id_penugasan"],))
            cur.execute("UPDATE transaksi_header SET status_pembayaran='Batal',total_tagihan=0 WHERE id_transaksi=%s",(id_transaksi,))
            cur.execute("""UPDATE reservasi_antrean SET status_antrean='Batal',unhandled=FALSE,
                alasan_tidak_terlayani=%s,ditutup_pada=LOCALTIMESTAMP WHERE id_reservasi=%s RETURNING *""",
                (alasan,transaction["id_reservasi"]))
            return cur.fetchone()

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

    def update_employee_account(self, employee_id, username, password_hash):
        import psycopg2
        try:
            with self._cur() as cur:
                cur.execute("""UPDATE app_users SET username=%s,password_hash=COALESCE(%s,password_hash)
                    WHERE id_karyawan=%s AND role IN ('employee','manager')
                    RETURNING id_user,username,role,id_karyawan""", (username,password_hash,employee_id))
                user = cur.fetchone()
                if not user:
                    raise NotFound("Akun karyawan tidak ditemukan")
                cur.execute("DELETE FROM app_sessions WHERE id_user=%s", (user["id_user"],))
                return user
        except psycopg2.errors.UniqueViolation:
            raise Conflict("Username sudah digunakan") from None

    def edit_service(self, service_id, body):
        row = self._one("""UPDATE layanan_salon SET nama_layanan=%s,kategori=%s,id_skill_dibutuhkan=%s,
            harga_dasar=%s,estimasi_durasi_menit=%s WHERE id_layanan=%s RETURNING *""",
            (body["nama_layanan"],body["kategori"],body["id_skill_dibutuhkan"],body["harga_dasar"],body["estimasi_durasi_menit"],service_id))
        if not row:
            raise NotFound("Layanan tidak ditemukan")
        return row

    def delete_record(self, kind, record_id):
        import psycopg2
        table, key = ("karyawan", "id_karyawan") if kind == "staff" else ("layanan_salon", "id_layanan")
        try:
            with self._cur() as cur:
                cur.execute(f"DELETE FROM {table} WHERE {key}=%s RETURNING {key}", (record_id,))
                if not cur.fetchone():
                    raise NotFound("Data tidak ditemukan")
        except psycopg2.errors.ForeignKeyViolation:
            raise Conflict("Tidak dapat dihapus karena masih terhubung dengan akun, jadwal, atau riwayat transaksi.") from None
        return {"deleted": record_id}

    def create_staff(self, nama, kontak, role, persentase_komisi):
        return self._one("""INSERT INTO karyawan (nama,kontak,role,persentase_komisi)
            VALUES (%s,%s,%s,%s) RETURNING *""", (nama,kontak,role,persentase_komisi))

    def staff_skills(self, employee_id):
        if not self._one("SELECT id_karyawan FROM karyawan WHERE id_karyawan=%s", (employee_id,)):
            raise NotFound("Karyawan tidak ditemukan")
        return {r["id_skill"]: r["level_keahlian"] for r in self._all(
            "SELECT id_skill,level_keahlian FROM karyawan_skills WHERE id_karyawan=%s", (employee_id,))}

    def save_staff_skills(self, employee_id, skills):
        with self._cur() as cur:
            cur.execute("SELECT id_karyawan FROM karyawan WHERE id_karyawan=%s FOR UPDATE", (employee_id,))
            if not cur.fetchone():
                raise NotFound("Karyawan tidak ditemukan")
            cur.execute("DELETE FROM karyawan_skills WHERE id_karyawan=%s", (employee_id,))
            for skill, level in skills.items():
                cur.execute("INSERT INTO karyawan_skills (id_karyawan,id_skill,level_keahlian) VALUES (%s,%s,%s)",
                            (employee_id,skill,level))
        return skills

    def list_users(self):
        return self._all("SELECT id_user,username,role,id_karyawan FROM app_users ORDER BY id_user")

    def list_leave(self, id_karyawan):
        return self._all("SELECT * FROM karyawan_libur WHERE id_karyawan=%s ORDER BY tanggal DESC", (id_karyawan,))

    def request_leave(self, id_karyawan, tanggal):
        with self._cur() as cur:
            # Serialize the count and insert so concurrent requests cannot exceed the daily quota.
            cur.execute("LOCK TABLE karyawan_libur IN SHARE ROW EXCLUSIVE MODE")
            cur.execute("SELECT CURRENT_DATE AS today")
            today = cur.fetchone()["today"]
            cur.execute("SELECT id_karyawan FROM karyawan WHERE id_karyawan=%s AND role IN ('Stylist','Therapist')", (id_karyawan,))
            if not cur.fetchone():
                raise NotFound("Karyawan tidak ditemukan")
            cur.execute("SELECT id_karyawan FROM karyawan_libur WHERE tanggal=%s", (tanggal,))
            validate_leave(id_karyawan,tanggal,today,cur.fetchall())
            cur.execute("INSERT INTO karyawan_libur (id_karyawan,tanggal) VALUES (%s,%s) RETURNING *", (id_karyawan,tanggal))
            return cur.fetchone()

    def create_user(self, username, password_hash, role, id_karyawan=None, *, first_owner=False):
        import psycopg2
        try:
            with self._cur() as cur:
                if first_owner:
                    # Serialize initial setup so simultaneous requests cannot create two owners.
                    cur.execute("LOCK TABLE app_users IN EXCLUSIVE MODE")
                    cur.execute("SELECT 1 FROM app_users WHERE role='owner'")
                    if cur.fetchone():
                        raise Conflict("Akun owner sudah ada. Silakan login.")
                cur.execute("""INSERT INTO app_users (username,password_hash,role,id_karyawan)
                               VALUES (%s,%s,%s,%s) RETURNING id_user,username,role,id_karyawan""",
                            (username, password_hash, role, id_karyawan))
                return cur.fetchone()
        except psycopg2.errors.UniqueViolation:
            raise Conflict("Username atau akun karyawan sudah digunakan") from None

    def get_user(self, username):
        return self._one("SELECT * FROM app_users WHERE username=%s", (username,))

    def create_session(self, token_hash, id_user, expires_at):
        with self._cur() as cur:
            cur.execute("DELETE FROM app_sessions WHERE expires_at <= CURRENT_TIMESTAMP")
            cur.execute("INSERT INTO app_sessions (token_hash,id_user,expires_at) VALUES (%s,%s,%s)",
                        (token_hash, id_user, expires_at))

    def session_user(self, token_hash):
        return self._one("""SELECT u.id_user,u.username,u.role,u.id_karyawan FROM app_sessions s
                            JOIN app_users u USING (id_user)
                            WHERE s.token_hash=%s AND s.expires_at > CURRENT_TIMESTAMP""", (token_hash,))

    def delete_session(self, token_hash):
        with self._cur() as cur:
            cur.execute("DELETE FROM app_sessions WHERE token_hash=%s", (token_hash,))

    def list_customers(self):
        return self._all("SELECT id_customer,nama_lengkap,no_hp,email FROM customers WHERE merged_into IS NULL ORDER BY nama_lengkap,id_customer")

    def live_register(self, nama, no_hp, id_layanan, id_karyawan=None, unhandled=False, email=None, alasan=None, canceled=False, harga_diharapkan=None):
        with self._cur() as c:
            c.execute("SELECT * FROM layanan_salon WHERE id_layanan=%s FOR SHARE", (id_layanan,))
            service = c.fetchone()
            if not service:
                raise NotFound("Layanan tidak ditemukan")
            if not unhandled and harga_diharapkan is not None and service["harga_dasar"] != harga_diharapkan:
                raise Conflict("Harga layanan berubah. Klik Ubah data, lalu Cari staf kembali untuk melihat harga terbaru.")
            if not unhandled:
                # Lock eligible staff before deciding, so two confirmations cannot take the same person.
                c.execute("""SELECT k.id_karyawan FROM karyawan k JOIN karyawan_skills ks USING (id_karyawan)
                    WHERE ks.id_skill=%s AND k.role IN ('Stylist','Therapist') AND k.status_tersedia
                    AND NOT EXISTS (SELECT 1 FROM karyawan_libur kl WHERE kl.id_karyawan=k.id_karyawan AND kl.tanggal=CURRENT_DATE)
                    ORDER BY k.akumulasi_nilai,k.last_assigned_at,k.id_karyawan FOR UPDATE OF k""",
                    (service["id_skill_dibutuhkan"],))
                candidates = c.fetchall()
                if not candidates or candidates[0]["id_karyawan"] != id_karyawan:
                    raise Conflict("Ketersediaan/giliran berubah. Tekan Cancel lalu Confirm kembali.")
                c.execute("SELECT id_karyawan FROM karyawan WHERE role='Manager' ORDER BY id_karyawan LIMIT 1")
                manager = c.fetchone()
                if not manager:
                    raise Invalid("Data manager belum tersedia")
            customer = self._customer(c, nama, no_hp, email)["id_customer"]
            c.execute("""SELECT 1 FROM reservasi_antrean WHERE id_customer=%s
                AND tipe_kedatangan='Walk-in' AND status_antrean IN ('Menunggu','Diproses')""", (customer,))
            if c.fetchone():
                raise Conflict("Customer masih memiliki kunjungan aktif")
            c.execute("""INSERT INTO reservasi_antrean
                (id_customer,id_layanan,waktu_booking,tipe_kedatangan,status_antrean,unhandled,alasan_tidak_terlayani,ditutup_pada)
                VALUES (%s,%s,LOCALTIMESTAMP,'Walk-in',%s,%s,%s,CASE WHEN %s THEN LOCALTIMESTAMP END) RETURNING *""",
                (customer,id_layanan,'Batal' if unhandled else 'Diproses',unhandled and not canceled,alasan,unhandled))
            booking = c.fetchone()
            if unhandled:
                return booking
            c.execute("""INSERT INTO transaksi_header (id_customer,id_reservasi,id_manager,live,total_tagihan)
                VALUES (%s,%s,%s,TRUE,%s) RETURNING id_transaksi""",
                (customer,booking["id_reservasi"],manager["id_karyawan"],service["harga_dasar"]))
            transaction = c.fetchone()["id_transaksi"]
            c.execute("""INSERT INTO detail_penugasan (id_transaksi,id_layanan,id_karyawan,harga_disepakati)
                VALUES (%s,%s,%s,%s) RETURNING *""", (transaction,id_layanan,id_karyawan,service["harga_dasar"]))
            return c.fetchone()

    def live_pay(self, id_transaksi, metode):
        with self._cur() as c:
            c.execute("SELECT * FROM transaksi_header WHERE id_transaksi=%s FOR UPDATE", (id_transaksi,))
            row = c.fetchone()
            if not row:
                raise NotFound("Transaksi tidak ditemukan")
            if row["status_pembayaran"] != 'Belum Lunas':
                raise Conflict("Pembayaran sudah dicatat atau dibatalkan")
            c.execute("SELECT 1 FROM detail_penugasan WHERE id_transaksi=%s AND status_tugas<>'Dibatalkan'", (id_transaksi,))
            if not c.fetchone():
                raise Conflict("Tidak ada layanan untuk dibayar")
            c.execute("""UPDATE transaksi_header SET status_pembayaran='Lunas', live=TRUE, metode_pembayaran=%s,
                waktu_bayar=LOCALTIMESTAMP WHERE id_transaksi=%s RETURNING *""", (metode,id_transaksi))
            return c.fetchone()

    def live_close(self, id_transaksi, reviews):
        with self._cur() as c:
            c.execute("SELECT * FROM transaksi_header WHERE id_transaksi=%s FOR UPDATE", (id_transaksi,))
            transaction = c.fetchone()
            if not transaction:
                raise NotFound("Transaksi tidak ditemukan")
            if transaction["status_pembayaran"] != 'Lunas' or transaction["checkout_selesai"]:
                raise Conflict("Bayar terlebih dahulu atau kunjungan sudah ditutup")
            c.execute("""SELECT * FROM detail_penugasan WHERE id_transaksi=%s
                AND status_tugas<>'Dibatalkan' ORDER BY id_karyawan FOR UPDATE""", (id_transaksi,))
            jobs = c.fetchall()
            if {j["id_penugasan"] for j in jobs} != set(reviews):
                raise Invalid("Feedback harus sesuai semua layanan pada transaksi")
            for job in jobs:
                review = reviews[job["id_penugasan"]]
                c.execute("SELECT 1 FROM karyawan WHERE id_karyawan=%s FOR UPDATE", (job["id_karyawan"],))
                c.execute("""UPDATE detail_penugasan SET status_tugas='Selesai',
                    rating_customer=COALESCE(rating_customer,%s), feedback=%s WHERE id_penugasan=%s""",
                    (review["rating"],review["feedback"],job["id_penugasan"]))
                c.execute("""UPDATE karyawan SET rating_rata_rata=COALESCE((SELECT AVG(rating_customer)
                    FROM detail_penugasan WHERE id_karyawan=%s AND status_tugas='Selesai'),0)
                    WHERE id_karyawan=%s""", (job["id_karyawan"],job["id_karyawan"]))
            c.execute("UPDATE transaksi_header SET checkout_selesai=TRUE WHERE id_transaksi=%s", (id_transaksi,))
            if transaction["id_reservasi"]:
                c.execute("UPDATE reservasi_antrean SET status_antrean='Selesai' WHERE id_reservasi=%s",
                    (transaction["id_reservasi"],))
            return {"id_transaksi": id_transaksi, "status": "Selesai"}

    # ---------- master ----------
    def list_layanan(self):
        return self._all("""SELECT l.*, s.nama_skill FROM layanan_salon l
                            LEFT JOIN skills s ON s.id_skill = l.id_skill_dibutuhkan ORDER BY l.id_layanan""")

    def get_layanan(self, id_layanan):
        return self._one("SELECT * FROM layanan_salon WHERE id_layanan=%s", (id_layanan,))

    def list_skills(self):
        return self._all("""SELECT s.*, (SELECT COUNT(*) FROM karyawan_skills ks JOIN karyawan k USING (id_karyawan)
            WHERE ks.id_skill=s.id_skill AND k.role IN ('Stylist','Therapist')) AS jumlah_karyawan
            FROM skills s ORDER BY s.nama_skill,s.id_skill""")

    def create_layanan(self, nama_layanan, kategori, id_skill_dibutuhkan, harga_dasar, estimasi_durasi_menit):
        with self._cur() as cur:
            cur.execute("SELECT 1 FROM skills WHERE id_skill=%s FOR SHARE",(id_skill_dibutuhkan,))
            if not cur.fetchone():
                raise Invalid("Keahlian tidak ditemukan. Muat ulang daftar keahlian.")
            cur.execute("""INSERT INTO layanan_salon(nama_layanan,kategori,id_skill_dibutuhkan,harga_dasar,estimasi_durasi_menit)
                VALUES (%s,%s,%s,%s,%s) RETURNING *""",
                (nama_layanan,kategori,id_skill_dibutuhkan,harga_dasar,estimasi_durasi_menit))
            return cur.fetchone()

    def update_harga(self, id_layanan, harga_dasar):
        row = self._one("UPDATE layanan_salon SET harga_dasar=%s WHERE id_layanan=%s RETURNING *",(harga_dasar,id_layanan))
        if not row:
            raise NotFound("Layanan tidak ditemukan. Muat ulang daftar layanan.")
        return row

    def list_karyawan(self):
        return self._all("""SELECT k.*, COALESCE((SELECT string_agg(s.nama_skill, ', ' ORDER BY s.nama_skill)
                            FROM karyawan_skills ks JOIN skills s USING (id_skill)
                            WHERE ks.id_karyawan=k.id_karyawan),'') AS skills
                            FROM karyawan k ORDER BY k.id_karyawan""")

    @staticmethod
    def _customer(cur, nama, no_hp, email=None):
        cur.execute("""INSERT INTO customers (nama_lengkap,no_hp,email) VALUES (%s,%s,%s)
            ON CONFLICT (lower(btrim(nama_lengkap)), (COALESCE(lower(btrim(email)),'')), (COALESCE(no_hp,'')))
            WHERE merged_into IS NULL DO UPDATE SET no_hp=EXCLUDED.no_hp RETURNING *""", normalize_customer(nama,no_hp,email))
        return cur.fetchone()

    def find_or_create_customer(self, nama, no_hp, email=None):
        with self._cur() as cur:
            return self._customer(cur,nama,no_hp,email)

    # ---------- algoritma ----------
    def get_candidates(self, id_layanan):
        return self._all("""
            SELECT k.id_karyawan, k.nama, k.akumulasi_nilai, k.last_assigned_at,
                   ks.level_keahlian, k.rating_rata_rata
            FROM karyawan k
            JOIN karyawan_skills ks ON ks.id_karyawan = k.id_karyawan
            JOIN layanan_salon l ON l.id_skill_dibutuhkan = ks.id_skill
            WHERE l.id_layanan = %s AND k.status_tersedia = TRUE
              AND NOT EXISTS (SELECT 1 FROM karyawan_libur kl WHERE kl.id_karyawan=k.id_karyawan AND kl.tanggal=CURRENT_DATE)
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
            c.execute("SELECT 1 FROM karyawan_libur WHERE id_karyawan=%s AND tanggal=CURRENT_DATE", (id_karyawan,))
            if c.fetchone():
                raise Conflict("Karyawan sedang libur hari ini")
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
                 t.id_reservasi, t.id_customer, t.status_pembayaran, t.total_tagihan, t.waktu_bayar,
                 t.metode_pembayaran, t.live, t.checkout_selesai, t.waktu_transaksi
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
            if transaction["live"]:
                raise Conflict("Kunjungan Live diselesaikan melalui pembayaran dan feedback oleh owner/manager")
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
                    c.execute("UPDATE reservasi_antrean SET status_antrean='Batal',ditutup_pada=LOCALTIMESTAMP WHERE id_reservasi=%s", (transaction["id_reservasi"],))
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
        sql = """SELECT r.*, c.nama_lengkap, c.no_hp, c.email, l.nama_layanan
                 FROM reservasi_antrean r JOIN customers c USING (id_customer)
                 LEFT JOIN layanan_salon l USING (id_layanan)"""
        if status:
            sql += " WHERE r.status_antrean=%s"
        return self._all(sql + " ORDER BY r.waktu_booking, r.id_reservasi", (status,) if status else ())

    def create_booking(self, nama, no_hp, id_layanan, waktu_booking, catatan=None, tipe="Booking", token_hash=None, email=None):
        with self._cur() as c:
            # Identity upsert locks the customer row, serializing duplicate visits.
            customer_id = self._customer(c,nama,no_hp,email)["id_customer"]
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
            c.execute("UPDATE reservasi_antrean SET status_antrean='Batal',ditutup_pada=LOCALTIMESTAMP WHERE id_reservasi=%s RETURNING *",
                      (id_reservasi,))
            return c.fetchone()

    def create_reservasi(self, id_customer, waktu_booking, tipe, catatan=None):
        return self._one("""INSERT INTO reservasi_antrean (id_customer, waktu_booking, tipe_kedatangan, catatan_request)
                            VALUES (%s,%s,%s,%s) RETURNING *""", (id_customer, waktu_booking, tipe, catatan))

    def update_reservasi(self, id_reservasi, status):
        row = self._one("""UPDATE reservasi_antrean SET status_antrean=%s,
                       ditutup_pada=CASE WHEN %s='Batal' THEN LOCALTIMESTAMP ELSE ditutup_pada END
                       WHERE id_reservasi=%s RETURNING *""", (status,status,id_reservasi))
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
