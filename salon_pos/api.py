import os
import hmac
import json
from collections import defaultdict, deque
from time import monotonic
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .errors import Conflict, Invalid, NotFound
from .service import SALON_TZ, SalonService
from .auth import AuthService
from .repository import LEAVE_QUOTA


class LeaveIn(BaseModel):
    model_config = {"extra": "forbid"}
    tanggal: date


class ServicePriceIn(BaseModel):
    model_config = {"extra":"forbid"}
    harga_dasar: Decimal = Field(gt=0,max_digits=12,decimal_places=2)


class ServiceIn(ServicePriceIn):
    nama_layanan: str = Field(min_length=1,max_length=100)
    kategori: str = Field(min_length=1,max_length=50)
    id_skill_dibutuhkan: int = Field(gt=0)
    estimasi_durasi_menit: int = Field(gt=0,le=1440,strict=True)


class StaffIn(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    nama: str = Field(min_length=1, max_length=100)
    kontak: str = Field(min_length=1, max_length=20)
    role: Literal["Manager", "Stylist", "Therapist", "Kasir"] = "Stylist"
    persentase_komisi: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)


class StaffSkillsIn(BaseModel):
    model_config = {"extra": "forbid"}
    skills: dict[int, Literal["Junior", "Senior", "Master"]]


class LoginIn(BaseModel):
    model_config = {"extra": "forbid"}
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=1, max_length=128)


class EmployeeAccountIn(LoginIn):
    id_karyawan: int = Field(gt=0)


class AccountUpdateIn(BaseModel):
    model_config = {"extra": "forbid"}
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(default="", max_length=128)


class CustomerIn(BaseModel):
    nama_lengkap: str
    no_hp: str


class ArrivalIn(BaseModel):
    model_config = {"extra": "forbid"}
    nama_lengkap: str = Field(min_length=1, max_length=100)
    no_hp: str = Field(min_length=1, max_length=30)
    catatan_request: Optional[str] = Field(default=None, max_length=1000)

class LiveIn(BaseModel):
    model_config = {"extra": "forbid"}
    nama_lengkap: str = Field(min_length=1, max_length=100)
    no_hp: Optional[str] = Field(default=None, max_length=30)
    email: Optional[str] = Field(default=None, max_length=100)
    id_layanan: int = Field(gt=0)

class LiveAcceptIn(LiveIn):
    id_karyawan: Optional[int] = Field(default=None, gt=0)
    unhandled: bool = False
    canceled: bool = False
    alasan: Optional[str] = Field(default=None,max_length=1000)
    harga_diharapkan: Optional[Decimal] = Field(default=None,gt=0,max_digits=12,decimal_places=2)

class ReasonIn(BaseModel):
    model_config = {"extra":"forbid"}
    alasan: str = Field(min_length=3,max_length=1000)

class HistoryJobIn(ReasonIn):
    version: int = Field(ge=0)
    harga_disepakati: Decimal = Field(gt=0,max_digits=12,decimal_places=2)
    komisi_tercatat: Decimal = Field(ge=0,max_digits=12,decimal_places=2)
    rating_customer: Optional[int] = Field(default=None,ge=1,le=5,strict=True)
    feedback: Optional[str] = Field(default=None,max_length=1000)
    waktu_selesai: datetime

class HistoryVisitIn(ReasonIn):
    version: int = Field(ge=0)
    unhandled: bool
    alasan_tidak_terlayani: str = Field(min_length=3,max_length=1000)

class LivePaymentIn(BaseModel):
    model_config = {"extra": "forbid"}
    metode: Literal["QRIS", "Debit", "Tunai"]

class ReviewIn(BaseModel):
    model_config = {"extra": "forbid"}
    id_penugasan: int = Field(gt=0)
    rating: Optional[int] = Field(default=None, ge=1, le=5, strict=True)
    feedback: Optional[str] = Field(default=None, max_length=1000)

class LiveCloseIn(BaseModel):
    model_config = {"extra": "forbid"}
    reviews: list[ReviewIn] = Field(min_length=1, max_length=100)


class PenugasanIn(BaseModel):
    id_customer: int
    id_manager: int
    id_layanan: int
    harga_disepakati: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    id_karyawan: Optional[int] = None      # kosong = otomatis pakai algoritma
    id_reservasi: Optional[int] = None
    id_transaksi: Optional[int] = None     # isi untuk tambah layanan ke transaksi yang sama

class SelesaiIn(BaseModel):
    rating_customer: Optional[int] = Field(default=None, ge=1, le=5)

class BayarIn(BaseModel):
    metode_pembayaran: Literal["Tunai", "QRIS", "Debit", "Transfer"]

class ReservasiIn(BaseModel):
    id_customer: int
    waktu_booking: datetime
    tipe_kedatangan: Literal["Walk-in", "Booking"]
    catatan_request: Optional[str] = None

class ReservasiStatusIn(BaseModel):
    status_antrean: Literal["Menunggu", "Diproses", "Selesai", "Batal"]

class BookingIn(BaseModel):
    nama_lengkap: str = Field(min_length=1, max_length=100)
    no_hp: str = Field(min_length=1, max_length=30)
    id_layanan: int = Field(gt=0)
    waktu_booking: Optional[datetime] = None
    tipe_kedatangan: Literal["Booking", "Walk-in"] = "Booking"
    catatan_request: Optional[str] = Field(default=None, max_length=1000)


class BookingAssignmentIn(BaseModel):
    id_manager: int = Field(gt=0)
    harga_disepakati: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    id_karyawan: Optional[int] = Field(default=None, gt=0)
    id_layanan: Optional[int] = Field(default=None, gt=0)

class BookingRatingIn(BaseModel):
    id_penugasan: int = Field(gt=0)
    rating_customer: int = Field(ge=1, le=5)


def create_app(service: Optional[SalonService] = None, *, manager_key=None, employee_keys=None) -> FastAPI:
    app = FastAPI(title="Salon POS & Assignment")
    app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
                       allow_methods=["*"], allow_headers=["*"])
    holder = {"svc": service}
    attempts = defaultdict(lambda: deque(maxlen=5))
    employee_keys = employee_keys if employee_keys is not None else json.loads(os.getenv("EMPLOYEE_API_KEYS", "{}"))
    if (not isinstance(employee_keys, dict) or any(not str(k).isdigit() or int(k) <= 0 or
            not isinstance(v, str) or not v for k, v in employee_keys.items()) or
            len(set(employee_keys.values())) != len(employee_keys)):
        raise ValueError("EMPLOYEE_API_KEYS harus berupa mapping ID karyawan ke kunci unik")

    def svc() -> SalonService:
        if holder["svc"] is None:  # lazy: baru konek DB saat request pertama
            from .repository import PostgresRepository
            holder["svc"] = SalonService(PostgresRepository())
        return holder["svc"]

    def session_user(authorization: Optional[str] = Header(default=None)):
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "Silakan login terlebih dahulu")
        user = AuthService(svc().repo).session_user(authorization[7:])
        if not user:
            raise HTTPException(401, "Sesi tidak valid atau sudah berakhir. Silakan login kembali")
        return user

    def manager_only(x_api_key: Optional[str] = Header(default=None),
                     authorization: Optional[str] = Header(default=None)):
        if authorization:
            if session_user(authorization)["role"] != "owner":
                raise HTTPException(403, "Halaman ini hanya untuk owner")
            return
        key = manager_key or os.getenv("MANAGER_API_KEY")
        if not key and service is None:
            raise HTTPException(503, "MANAGER_API_KEY belum dikonfigurasi pada server")
        if key and not hmac.compare_digest((x_api_key or "").encode(), key.encode()):
            raise HTTPException(401, "API key manager tidak valid")

    def live_only(x_api_key: Optional[str] = Header(default=None),
                  authorization: Optional[str] = Header(default=None)):
        if authorization:
            if session_user(authorization)["role"] not in ("owner", "manager"):
                raise HTTPException(403, "Live hanya untuk owner atau manager")
        else:
            manager_only(x_api_key, authorization)

    def employee_only(x_employee_key: Optional[str] = Header(default=None),
                      authorization: Optional[str] = Header(default=None)):
        if authorization:
            user = session_user(authorization)
            if user["role"] != "employee":
                raise HTTPException(403, "Halaman ini hanya untuk karyawan")
            return user["id_karyawan"]
        for employee_id, key in employee_keys.items():
            if hmac.compare_digest((x_employee_key or "").encode(), key.encode()):
                return int(employee_id)
        raise HTTPException(401, "Kunci karyawan tidak valid")

    for exc, code in ((NotFound, 404), (Conflict, 409), (Invalid, 422)):
        app.add_exception_handler(
            exc, lambda r, e, code=code: JSONResponse({"detail": str(e)}, status_code=code))

    def check_attempts(request):
        # shortcut: per-process limiter; use a shared limiter before multi-worker deployment.
        host = request.client.host if request.client else "local"
        now = monotonic()
        history = attempts[host]
        while history and now - history[0] >= 60:
            history.popleft()
        if len(history) >= 5:
            raise HTTPException(429, "Terlalu banyak percobaan. Coba lagi dalam satu menit", headers={"Retry-After": "60"})
        return history

    @app.post("/auth/login")
    def login(b: LoginIn, request: Request, s=Depends(svc)):
        history = check_attempts(request)
        result = AuthService(s.repo).login(b.username, b.password)
        if not result:
            history.append(monotonic())
            raise HTTPException(401, "Username atau password salah")
        return result

    @app.get("/auth/setup-status")
    def setup_status(s=Depends(svc)):
        return {"needs_owner": not any(u["role"] == "owner" for u in s.repo.list_users())}

    @app.post("/auth/setup-owner", status_code=201)
    def setup_owner(b: LoginIn, request: Request, s=Depends(svc)):
        if request.headers.get("origin") or not request.client or request.client.host not in ("127.0.0.1", "::1"):
            raise HTTPException(403, "Setup owner hanya tersedia dari aplikasi di komputer lokal")
        history = check_attempts(request)
        history.append(monotonic())
        auth = AuthService(s.repo)
        auth.create_account(b.username, b.password, role="owner", first_owner=True)
        return auth.login(b.username, b.password)

    def account_owner(user=Depends(session_user)):
        if user["role"] != "owner":
            raise HTTPException(403, "Pengelolaan akun hanya untuk owner")
        return user

    @app.get("/accounts/employees", dependencies=[Depends(account_owner)])
    def employee_accounts(s=Depends(svc)):
        return {"employees": [k for k in s.repo.list_karyawan() if k["role"] in ("Manager", "Stylist", "Therapist")],
                "accounts": [u for u in s.repo.list_users() if u["role"] in ("employee", "manager")]}

    @app.post("/accounts/employees", status_code=201, dependencies=[Depends(account_owner)])
    def create_employee_account(b: EmployeeAccountIn, s=Depends(svc)):
        employee = next((k for k in s.repo.list_karyawan() if k["id_karyawan"] == b.id_karyawan), None)
        role = "manager" if employee and employee["role"] == "Manager" else "employee"
        return AuthService(s.repo).create_account(b.username, b.password, role, b.id_karyawan)

    @app.put("/accounts/employees/{employee_id}", dependencies=[Depends(account_owner)])
    def update_employee_account(employee_id: int, b: AccountUpdateIn, s=Depends(svc)):
        return AuthService(s.repo).update_employee_account(employee_id, b.username, b.password)

    @app.post("/staff", status_code=201, dependencies=[Depends(account_owner)])
    def create_staff(b: StaffIn, s=Depends(svc)):
        return s.repo.create_staff(**b.model_dump())

    @app.get("/staff/{employee_id}/skills", dependencies=[Depends(account_owner)])
    def staff_skills(employee_id: int, s=Depends(svc)):
        return s.repo.staff_skills(employee_id)

    @app.put("/staff/{employee_id}/skills", dependencies=[Depends(account_owner)])
    def save_staff_skills(employee_id: int, b: StaffSkillsIn, s=Depends(svc)):
        if not set(b.skills).issubset({r["id_skill"] for r in s.repo.list_skills()}):
            raise Invalid("Keahlian tidak ditemukan")
        return s.repo.save_staff_skills(employee_id, b.skills)

    @app.get("/auth/me")
    def me(user=Depends(session_user)):
        return user

    @app.post("/auth/logout")
    def logout(authorization: str = Header(default=""), user=Depends(session_user), s=Depends(svc)):
        AuthService(s.repo).logout(authorization[7:])
        return {"status": "ok"}

    @app.post("/live/preview", dependencies=[Depends(live_only)])
    def live_preview(b: LiveIn, s=Depends(svc)):
        return s.live_preview(b.nama_lengkap,b.no_hp,b.id_layanan,b.email)

    @app.post("/live", status_code=201, dependencies=[Depends(live_only)])
    def live_register(b: LiveAcceptIn, s=Depends(svc)):
        return s.live_register(b.nama_lengkap,b.no_hp,b.id_layanan,b.id_karyawan,b.unhandled,email=b.email,alasan=b.alasan,canceled=b.canceled,harga_diharapkan=b.harga_diharapkan)

    @app.get("/catalog", dependencies=[Depends(live_only)])
    def catalog(s=Depends(svc)):
        return {"source":s.repo.source_info(),"layanan":s.repo.list_layanan()}

    @app.post("/live/{transaction_id}/cancel", dependencies=[Depends(live_only)])
    def live_cancel(transaction_id: int, b: ReasonIn, s=Depends(svc)):
        return s.repo.live_cancel(transaction_id,s.history_reason(b.alasan))

    @app.get("/history/{jenis}/{entity_id}/edits", dependencies=[Depends(account_owner)])
    def history_edits(jenis: Literal["layanan","kunjungan"], entity_id: int, s=Depends(svc)):
        return s.repo.history_edits(jenis,entity_id)

    @app.put("/history/layanan/{entity_id}")
    def edit_job(entity_id: int, b: HistoryJobIn, user=Depends(account_owner), s=Depends(svc)):
        return s.edit_history("layanan",entity_id,b.model_dump(),user["username"])

    @app.put("/history/kunjungan/{entity_id}")
    def edit_visit(entity_id: int, b: HistoryVisitIn, user=Depends(account_owner), s=Depends(svc)):
        return s.edit_history("kunjungan",entity_id,b.model_dump(),user["username"])

    @app.get("/live", dependencies=[Depends(live_only)])
    def live_ongoing(s=Depends(svc)):
        return s.ongoing()

    @app.post("/live/{transaction_id}/pay", dependencies=[Depends(live_only)])
    def live_pay(transaction_id: int, b: LivePaymentIn, s=Depends(svc)):
        return s.live_pay(transaction_id,b.metode)

    @app.post("/live/{transaction_id}/close", dependencies=[Depends(live_only)])
    def live_close(transaction_id: int, b: LiveCloseIn, s=Depends(svc)):
        return s.live_close(transaction_id,[r.model_dump() for r in b.reviews])

    @app.get("/dashboard", dependencies=[Depends(account_owner)])
    def dashboard(start: Optional[date] = None, end: Optional[date] = None, s=Depends(svc)):
        return s.dashboard(start,end)

    @app.get("/management/{kind}", dependencies=[Depends(account_owner)])
    def management(kind: Literal["customers", "employees"], q: str = Query(default="", max_length=100), s=Depends(svc)):
        return s.management(kind,q)

    @app.get("/management/employees/{employee_id}/income", dependencies=[Depends(account_owner)])
    def employee_monthly_income(employee_id: int, month: Optional[str] = Query(default=None,max_length=7), s=Depends(svc)):
        return s.employee_monthly_income(employee_id,month)

    @app.get("/management/{kind}/{entity_id}", dependencies=[Depends(account_owner)])
    def history(kind: Literal["customers", "employees"], entity_id: int, s=Depends(svc)):
        return s.management(kind,entity_id=entity_id)

    @app.get("/layanan")
    def layanan(s=Depends(svc)): return s.repo.list_layanan()

    @app.get("/skills", dependencies=[Depends(account_owner)])
    def skills(s=Depends(svc)):
        return s.repo.list_skills()

    @app.post("/layanan",status_code=201,dependencies=[Depends(account_owner)])
    def create_service(b: ServiceIn, s=Depends(svc)):
        return s.create_layanan(**b.model_dump())

    @app.put("/layanan/{service_id}", dependencies=[Depends(account_owner)])
    def edit_service(service_id: int, b: ServiceIn, s=Depends(svc)):
        body = b.model_dump()
        body["nama_layanan"], body["kategori"] = b.nama_layanan.strip(), b.kategori.strip()
        if not body["nama_layanan"] or not body["kategori"]:
            raise Invalid("Nama layanan dan kategori wajib diisi")
        if not any(r["id_skill"] == b.id_skill_dibutuhkan for r in s.repo.list_skills()):
            raise Invalid("Keahlian tidak ditemukan")
        return s.repo.edit_service(service_id, body)

    @app.delete("/layanan/{service_id}", dependencies=[Depends(account_owner)])
    def delete_service(service_id: int, s=Depends(svc)):
        return s.repo.delete_record("service", service_id)

    @app.delete("/staff/{employee_id}", dependencies=[Depends(account_owner)])
    def delete_staff(employee_id: int, s=Depends(svc)):
        return s.repo.delete_record("staff", employee_id)

    @app.patch("/layanan/{id_layanan}/harga",dependencies=[Depends(account_owner)])
    def update_service_price(id_layanan: int, b: ServicePriceIn, s=Depends(svc)):
        return s.repo.update_harga(id_layanan,b.harga_dasar)

    @app.get("/karyawan", dependencies=[Depends(manager_only)])
    def karyawan(s=Depends(svc)): return s.repo.list_karyawan()

    @app.post("/customers", dependencies=[Depends(manager_only)])
    def customers(body: CustomerIn, s=Depends(svc)):
        return s.repo.find_or_create_customer(body.nama_lengkap, body.no_hp)

    @app.get("/layanan/{id_layanan}/rekomendasi", dependencies=[Depends(manager_only)])
    def rekomendasi(id_layanan: int, s=Depends(svc)): return s.rekomendasi(id_layanan)

    @app.post("/bookings", status_code=201)
    def booking(b: BookingIn, s=Depends(svc)):
        row = s.booking(b.nama_lengkap, b.no_hp, b.id_layanan, b.waktu_booking, b.catatan_request, b.tipe_kedatangan)
        return dict(id_reservasi=row["id_reservasi"], status_antrean=row["status_antrean"],
                    id_layanan=row["id_layanan"], waktu_booking=row["waktu_booking"].replace(tzinfo=SALON_TZ),
                    booking_token=row["booking_token"])

    @app.post("/arrivals", status_code=201, dependencies=[Depends(manager_only)])
    def arrival(b: ArrivalIn, s=Depends(svc)):
        row = s.arrival(b.nama_lengkap, b.no_hp, b.catatan_request)
        return {"id_reservasi": row["id_reservasi"], "status_antrean": row["status_antrean"],
                "id_layanan": row["id_layanan"], "waktu_booking": row["waktu_booking"].replace(tzinfo=SALON_TZ)}

    @app.get("/bookings/{id_reservasi}")
    def booking_status(id_reservasi: int, x_booking_token: str = Header(default=""), s=Depends(svc)):
        return s.booking_status(id_reservasi, x_booking_token)

    @app.post("/bookings/{id_reservasi}/rating")
    def booking_rating(id_reservasi: int, b: BookingRatingIn, x_booking_token: str = Header(default=""), s=Depends(svc)):
        return s.rate_booking(id_reservasi, x_booking_token, b.id_penugasan, b.rating_customer)

    @app.get("/reservasi", dependencies=[Depends(manager_only)])
    def list_reservasi(status: Optional[Literal["Menunggu", "Diproses", "Selesai", "Batal"]] = None,
                       s=Depends(svc)): return s.repo.list_reservasi(status)

    @app.post("/reservasi/{id_reservasi}/batal", dependencies=[Depends(manager_only)])
    def cancel_booking(id_reservasi: int, s=Depends(svc)):
        return s.repo.cancel_booking(id_reservasi)

    @app.post("/reservasi/{id_reservasi}/assign", status_code=201, dependencies=[Depends(manager_only)])
    def assign_booking(id_reservasi: int, b: BookingAssignmentIn, s=Depends(svc)):
        return s.assign_booking(id_reservasi, b.id_manager, b.harga_disepakati, b.id_karyawan, b.id_layanan)

    @app.get("/employee/me")
    def employee_dashboard(employee_id=Depends(employee_only), s=Depends(svc)):
        return s.employee_dashboard(employee_id)

    @app.get("/employee/leave")
    def employee_leave(employee_id=Depends(employee_only), s=Depends(svc)):
        return {"libur":s.repo.list_leave(employee_id),"kuota":LEAVE_QUOTA,
                "tanggal_minimal":datetime.now(SALON_TZ).date()+timedelta(days=7)}

    @app.post("/employee/leave", status_code=201)
    def request_leave(b: LeaveIn, employee_id=Depends(employee_only), s=Depends(svc)):
        return s.repo.request_leave(employee_id,b.tanggal)

    @app.post("/employee/penugasan/{id_penugasan}/selesai")
    def employee_finish(id_penugasan: int, employee_id=Depends(employee_only), s=Depends(svc)):
        return s.employee_finish(employee_id, id_penugasan)

    @app.post("/reservasi", dependencies=[Depends(manager_only)])
    def create_reservasi(b: ReservasiIn, s=Depends(svc)):
        return s.repo.create_reservasi(b.id_customer, b.waktu_booking, b.tipe_kedatangan, b.catatan_request)

    @app.patch("/reservasi/{id_reservasi}", dependencies=[Depends(manager_only)])
    def patch_reservasi(id_reservasi: int, b: ReservasiStatusIn, s=Depends(svc)):
        return s.update_reservasi(id_reservasi, b.status_antrean)

    @app.get("/penugasan", dependencies=[Depends(manager_only)])
    def list_penugasan(status: Optional[Literal["Proses", "Selesai", "Dibatalkan"]] = None, s=Depends(svc)):
        return s.repo.list_penugasan(status)

    @app.post("/penugasan", status_code=201, dependencies=[Depends(manager_only)])
    def penugasan(b: PenugasanIn, s=Depends(svc)):
        return s.assign(b.id_customer, b.id_manager, b.id_layanan, b.harga_disepakati,
                        b.id_karyawan, b.id_reservasi, b.id_transaksi)

    @app.post("/penugasan/{id_penugasan}/selesai", dependencies=[Depends(manager_only)])
    def selesai(id_penugasan: int, b: SelesaiIn = SelesaiIn(), s=Depends(svc)):
        return s.selesai(id_penugasan, b.rating_customer)

    @app.post("/penugasan/{id_penugasan}/batal", dependencies=[Depends(manager_only)])
    def batal(id_penugasan: int, s=Depends(svc)): return s.batal(id_penugasan)

    @app.post("/transaksi/{id_transaksi}/bayar", dependencies=[Depends(manager_only)])
    def bayar(id_transaksi: int, b: BayarIn, s=Depends(svc)):
        return s.bayar(id_transaksi, b.metode_pembayaran)

    def _laporan(jenis):
        def handler(start: date = Query(...), end: date = Query(...), s=Depends(svc)):
            return s.laporan(jenis, start, end)
        return handler

    for jenis in ("keuangan", "layanan", "karyawan"):
        app.get(f"/laporan/{jenis}", dependencies=[Depends(manager_only)])(_laporan(jenis))

    return app


app = create_app()
