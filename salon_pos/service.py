from .assignment import Candidate, explain, rank_candidates
from .errors import Conflict, Invalid, NotFound
from .repository import SalonRepository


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
        if harga_disepakati <= 0:
            raise Invalid("harga_disepakati harus > 0")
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

    def update_reservasi(self, id_reservasi, status):
        if status not in ("Menunggu", "Diproses", "Selesai", "Batal"):
            raise Invalid("status tidak valid")
        return self.repo.update_reservasi(id_reservasi, status)

    def laporan(self, jenis, start, end):
        if start > end:
            raise Invalid("start harus <= end")
        return getattr(self.repo, f"laporan_{jenis}")(start, end)
