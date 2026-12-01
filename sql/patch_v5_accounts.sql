BEGIN;
CREATE TABLE IF NOT EXISTS app_users (
    id_user SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('owner', 'employee', 'customer')),
    id_karyawan INT UNIQUE REFERENCES karyawan(id_karyawan),
    CHECK ((role = 'employee' AND id_karyawan IS NOT NULL) OR
           (role <> 'employee' AND id_karyawan IS NULL))
);
CREATE TABLE IF NOT EXISTS app_sessions (
    token_hash CHAR(64) PRIMARY KEY,
    id_user INT NOT NULL REFERENCES app_users(id_user) ON DELETE CASCADE,
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_app_sessions_expiry ON app_sessions(expires_at);
COMMIT;
