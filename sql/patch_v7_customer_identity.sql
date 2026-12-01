BEGIN;
ALTER TABLE customers DROP CONSTRAINT IF EXISTS customers_no_hp_key;
ALTER TABLE customers ADD COLUMN IF NOT EXISTS merged_into INTEGER REFERENCES customers(id_customer);
-- Keep existing IDs/history; normalize contacts so legacy phone formats match new visits.
UPDATE customers SET no_hp=NULLIF(regexp_replace(no_hp,'[[:space:]()-]','','g'),'');
UPDATE customers SET no_hp = CASE
    WHEN no_hp ~ '^0[0-9]{8,13}$' THEN '+62' || substr(no_hp,2)
    WHEN no_hp ~ '^62[0-9]{8,13}$' THEN '+' || no_hp
    ELSE no_hp END;
UPDATE customers SET email=NULLIF(lower(btrim(email)),'');
-- Preserve duplicate records as aliases, moving visit history to the oldest ID.
WITH identities AS (
    SELECT id_customer, MIN(id_customer) OVER (PARTITION BY lower(btrim(nama_lengkap)),
        COALESCE(lower(btrim(email)),''), COALESCE(no_hp,'')) AS canonical
    FROM customers WHERE merged_into IS NULL
)
UPDATE customers c SET merged_into=i.canonical FROM identities i
WHERE c.id_customer=i.id_customer AND i.id_customer<>i.canonical;
UPDATE reservasi_antrean r SET id_customer=c.merged_into FROM customers c
WHERE r.id_customer=c.id_customer AND c.merged_into IS NOT NULL;
UPDATE transaksi_header t SET id_customer=c.merged_into FROM customers c
WHERE t.id_customer=c.id_customer AND c.merged_into IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS customers_identity_key ON customers
    (lower(btrim(nama_lengkap)), (COALESCE(lower(btrim(email)),'')), (COALESCE(no_hp,'')))
    WHERE merged_into IS NULL;
COMMIT;
