import os
from datetime import date, datetime
from typing import Literal, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .errors import Conflict, Invalid, NotFound
from .service import SalonService


class CustomerIn(BaseModel):
    nama_lengkap: str
    no_hp: str

class PenugasanIn(BaseModel):
    id_customer: int
    id_manager: int
    id_layanan: int
    harga_disepakati: float = Field(gt=0)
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


def create_app(service: Optional[SalonService] = None) -> FastAPI:
    app = FastAPI(title="Salon POS & Assignment")
    app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
                       allow_methods=["*"], allow_headers=["*"])
    holder = {"svc": service}

    def svc() -> SalonService:
        if holder["svc"] is None:  # lazy: baru konek DB saat request pertama
            from .repository import PostgresRepository
            holder["svc"] = SalonService(PostgresRepository())
        return holder["svc"]

    def manager_only(x_api_key: Optional[str] = Header(default=None)):
        key = os.getenv("MANAGER_API_KEY")  # kosong = auth nonaktif (dev)
        if key and x_api_key != key:
            raise HTTPException(401, "API key manager tidak valid")

    for exc, code in ((NotFound, 404), (Conflict, 409), (Invalid, 422)):
        app.add_exception_handler(
            exc, lambda r, e, code=code: JSONResponse({"detail": str(e)}, status_code=code))

    @app.get("/layanan")
    def layanan(s=Depends(svc)): return s.repo.list_layanan()

    @app.get("/karyawan")
    def karyawan(s=Depends(svc)): return s.repo.list_karyawan()

    @app.post("/customers")
    def customers(body: CustomerIn, s=Depends(svc)):
        return s.repo.find_or_create_customer(body.nama_lengkap, body.no_hp)

    @app.get("/layanan/{id_layanan}/rekomendasi")
    def rekomendasi(id_layanan: int, s=Depends(svc)): return s.rekomendasi(id_layanan)

    @app.get("/reservasi")
    def list_reservasi(status: Optional[str] = None, s=Depends(svc)): return s.repo.list_reservasi(status)

    @app.post("/reservasi")
    def create_reservasi(b: ReservasiIn, s=Depends(svc)):
        return s.repo.create_reservasi(b.id_customer, b.waktu_booking, b.tipe_kedatangan, b.catatan_request)

    @app.patch("/reservasi/{id_reservasi}", dependencies=[Depends(manager_only)])
    def patch_reservasi(id_reservasi: int, b: ReservasiStatusIn, s=Depends(svc)):
        return s.update_reservasi(id_reservasi, b.status_antrean)

    @app.get("/penugasan")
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
