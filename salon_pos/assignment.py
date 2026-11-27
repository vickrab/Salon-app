"""Algoritma alokasi (pure logic, tanpa DB).

Aturan: akumulasi_nilai terkecil dulu; jika sama -> last_assigned_at terlama
(giliran); jika masih sama -> id_karyawan terkecil (deterministik).
Filter role/tersedia/skill dilakukan oleh repository saat mengambil kandidat.
"""
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Candidate:
    id_karyawan: int
    nama: str
    akumulasi_nilai: float
    last_assigned_at: datetime
    level_keahlian: str = "Junior"
    rating_rata_rata: float = 0.0


def rank_candidates(cands: list[Candidate]) -> list[Candidate]:
    return sorted(cands, key=lambda c: (float(c.akumulasi_nilai), c.last_assigned_at, c.id_karyawan))


def explain(ranked: list[Candidate], idx: int) -> str:
    c = ranked[idx]
    if idx == 0:
        if len(ranked) > 1 and float(ranked[1].akumulasi_nilai) == float(c.akumulasi_nilai):
            return "Akumulasi sama dengan kandidat lain; dipilih karena giliran terlama"
        return "Akumulasi nilai layanan paling sedikit"
    return f"Alternatif #{idx} (akumulasi lebih tinggi / giliran lebih baru)"
