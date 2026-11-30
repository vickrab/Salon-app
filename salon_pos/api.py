import os
import hmac
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .errors import Conflict, Invalid, NotFound
from .service import SALON_TZ, SalonService


class CustomerIn(BaseModel):
    nama_lengkap: str
    no_hp: str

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

    def manager_only(x_api_key: Optional[str] = Header(default=None)):
        key = manager_key or os.getenv("MANAGER_API_KEY")
        if not key and service is None:
            raise HTTPException(503, "MANAGER_API_KEY belum dikonfigurasi pada server")
        if key and not hmac.compare_digest((x_api_key or "").encode(), key.encode()):
            raise HTTPException(401, "API key manager tidak valid")

    def employee_only(x_employee_key: Optional[str] = Header(default=None)):
        for employee_id, key in employee_keys.items():
            if hmac.compare_digest((x_employee_key or "").encode(), key.encode()):
                return int(employee_id)
        raise HTTPException(401, "Kunci karyawan tidak valid")

    for exc, code in ((NotFound, 404), (Conflict, 409), (Invalid, 422)):
        app.add_exception_handler(
            exc, lambda r, e, code=code: JSONResponse({"detail": str(e)}, status_code=code))

    @app.get("/layanan")
    def layanan(s=Depends(svc)): return s.repo.list_layanan()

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
