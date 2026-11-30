"""HTTP client untuk GUI; koneksi database hanya berada di backend."""
import os

import httpx


class SalonApi:
    def __init__(self, *, owner=False, employee=False, key=None):
        self.base_url = os.getenv("SALON_API_URL", "http://127.0.0.1:8000").rstrip("/")
        self.headers = {}
        if owner:
            self.headers["X-API-Key"] = key or os.getenv("MANAGER_API_KEY", "")
        elif employee:
            self.headers["X-Employee-Key"] = key or os.getenv("EMPLOYEE_API_KEY", "")

    def request(self, method, path, **kwargs):
        try:
            headers = {**self.headers, **kwargs.pop("headers", {})}
            response = httpx.request(method, self.base_url + path, headers=headers, timeout=10, **kwargs)
        except httpx.RequestError as exc:
            raise ValueError("Tidak dapat menghubungi server. Hasil perubahan mungkin belum diketahui; "
                             "minta owner memeriksa antrean/pekerjaan sebelum mencoba lagi.") from exc
        if response.is_error:
            if response.status_code >= 500:
                raise ValueError("Server bermasalah. Minta owner memeriksa koneksi dan migrasi database.")
            try:
                detail = response.json().get("detail", "Permintaan ditolak")
            except ValueError:
                detail = "Respons server tidak valid"
            if isinstance(detail, list):
                detail = "; ".join(f"{e['loc'][-1]}: {e['msg']}" for e in detail)
            raise ValueError(str(detail))
        return response.json()
