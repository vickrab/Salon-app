BEGIN;
ALTER TABLE customers ALTER COLUMN no_hp DROP NOT NULL;
ALTER TABLE reservasi_antrean ADD COLUMN IF NOT EXISTS unhandled BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE detail_penugasan ADD COLUMN IF NOT EXISTS feedback TEXT;
ALTER TABLE transaksi_header ADD COLUMN IF NOT EXISTS live BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE transaksi_header ADD COLUMN IF NOT EXISTS checkout_selesai BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE app_users DROP CONSTRAINT IF EXISTS app_users_role_check;
ALTER TABLE app_users ADD CONSTRAINT app_users_role_check CHECK (role IN ('owner','manager','employee','customer'));
ALTER TABLE app_users DROP CONSTRAINT IF EXISTS app_users_check;
ALTER TABLE app_users ADD CONSTRAINT app_users_check CHECK (
    (role IN ('employee','manager') AND id_karyawan IS NOT NULL) OR
    (role IN ('owner','customer') AND id_karyawan IS NULL));
COMMIT;
