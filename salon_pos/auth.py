"""Akun aplikasi dan sesi; tidak menyimpan password atau token sesi mentah."""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import re
import secrets

from .errors import Invalid

ITERATIONS = 600_000


def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest}"


def verify_password(password, encoded):
    try:
        algorithm, rounds, salt, expected = encoded.split("$")
        if algorithm != "pbkdf2_sha256" or int(rounds) != ITERATIONS:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds)).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def public_user(user):
    return {key: user[key] for key in ("id_user", "username", "role", "id_karyawan")}


class AuthService:
    def __init__(self, repo):
        self.repo = repo

    def create_account(self, username, password, role, id_karyawan=None, *, first_owner=False):
        username = username.strip().lower()
        if not re.fullmatch(r"[a-z0-9_.-]{3,50}", username):
            raise Invalid("Username 3-50 karakter: huruf, angka, titik, garis bawah atau tanda minus")
        if not 8 <= len(password) <= 128 or not password.strip():
            raise Invalid("Password harus 8-128 karakter dan tidak boleh hanya spasi")
        if role not in ("owner", "manager", "employee") or (first_owner and role != "owner"):
            raise Invalid("Peran akun tidak valid")
        if role in ("employee", "manager"):
            allowed = ("Manager",) if role == "manager" else ("Stylist", "Therapist")
            if not any(k["id_karyawan"] == id_karyawan and k["role"] in allowed
                       for k in self.repo.list_karyawan()):
                raise Invalid("Pilih karyawan dengan peran yang sesuai")
        elif id_karyawan is not None:
            raise Invalid("Hanya akun karyawan yang boleh dihubungkan dengan ID karyawan")
        return self.repo.create_user(username, hash_password(password), role, id_karyawan, first_owner=first_owner)

    def update_employee_account(self, employee_id, username, password):
        username = username.strip().lower()
        if not re.fullmatch(r"[a-z0-9_.-]{3,50}", username):
            raise Invalid("Username 3-50 karakter: huruf, angka, titik, garis bawah atau tanda minus")
        if password and (not 8 <= len(password) <= 128 or not password.strip()):
            raise Invalid("Password harus 8-128 karakter dan tidak boleh hanya spasi")
        return self.repo.update_employee_account(employee_id, username, hash_password(password) if password else None)

    def login(self, username, password):
        user = self.repo.get_user(username.strip().lower())
        # Unknown users still perform the password hash to avoid a quick username oracle.
        encoded = user["password_hash"] if user else f"pbkdf2_sha256${ITERATIONS}${'00' * 16}${'00' * 32}"
        valid = verify_password(password, encoded)
        if not user or not valid or user["role"] not in ("owner", "manager", "employee"):
            return None
        token = secrets.token_urlsafe(32)
        self.repo.create_session(hashlib.sha256(token.encode()).hexdigest(), user["id_user"],
                                 datetime.now(timezone.utc) + timedelta(hours=12))
        return {"access_token": token, "token_type": "bearer", "user": public_user(user)}

    def session_user(self, token):
        user = self.repo.session_user(hashlib.sha256(token.encode()).hexdigest())
        return user if user and user["role"] in ("owner", "manager", "employee") else None

    def logout(self, token):
        self.repo.delete_session(hashlib.sha256(token.encode()).hexdigest())
