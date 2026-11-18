class NotFound(Exception):
    """Data tidak ditemukan -> HTTP 404"""

class Conflict(Exception):
    """Konflik state (mis. karyawan sibuk) -> HTTP 409"""

class Invalid(Exception):
    """Validasi bisnis gagal -> HTTP 422"""
