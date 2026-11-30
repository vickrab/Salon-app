"""Demo lokal; semua data dihapus saat server berhenti."""
from .api import create_app
from .memory_repo import MemoryRepository
from .service import SalonService


def create_demo_app():
    repo = MemoryRepository()
    repo.add_layanan(1, "Potong rambut", 1, 75000)
    repo.add_layanan(2, "Creambath", 2, 120000)
    repo.add_karyawan(1, "Sari", skills={1: "Senior", 2: "Senior"})
    repo.add_karyawan(2, "Dewi", skills={1: "Junior"})
    repo.add_karyawan(9, "Owner", role="Manager")
    return create_app(SalonService(repo), manager_key="owner-demo",
                      employee_keys={"1": "sari-demo", "2": "dewi-demo"})
