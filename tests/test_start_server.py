import json
from unittest.mock import MagicMock

import pytest

import start_server


@pytest.mark.parametrize("detail, expected", [
    ('password authentication failed for user "postgres"', "Password PostgreSQL ditolak"),
    ('no password supplied', "belum diberikan"),
    ('database "salon" does not exist', "tidak ditemukan"),
    ('connection refused', "tidak dapat dihubungi"),
    ('timeout expired', "tidak dapat dihubungi"),
    ('unknown error', "Operasi database gagal"),
])
def test_database_errors_are_actionable_without_exposing_secrets(detail, expected):
    error = start_server.psycopg2.OperationalError(detail + ' password=secret-value')
    message = start_server.database_error_message(error)
    assert expected in message
    assert 'secret-value' not in message


def test_keys_require_all_staff_and_unique_secrets(monkeypatch):
    monkeypatch.setenv("MANAGER_API_KEY", "owner-secret")
    monkeypatch.setenv("EMPLOYEE_API_KEYS", '{"1":"staff-secret"}')
    start_server.configure_keys([(1, "Sari")])
    assert json.loads(start_server.os.environ["EMPLOYEE_API_KEYS"]) == {"1": "staff-secret"}
    for keys in ({}, {"2": "staff-secret"}, {"1": "owner-secret"}, {"1": " "}):
        monkeypatch.setenv("EMPLOYEE_API_KEYS", json.dumps(keys))
        with pytest.raises(ValueError):
            start_server.configure_keys([(1, "Sari")])


def test_dsn_quotes_password_without_saving_it(monkeypatch):
    from psycopg2.extensions import parse_dsn
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("PGPASSWORD", raising=False)
    monkeypatch.setattr("builtins.input", lambda _: "")
    monkeypatch.setattr(start_server, "getpass", lambda _: "a' b\\c@d")
    assert parse_dsn(start_server.database_dsn())["password"] == "a' b\\c@d"
    assert "DATABASE_URL" not in start_server.os.environ


def ready_connection():
    connection = MagicMock()
    cur = connection.cursor.return_value.__enter__.return_value
    cur.fetchone.side_effect = [("public",), (True,), (1,)]
    cur.fetchall.side_effect = [
        [(name,) for name in start_server.BASE_TABLES],
        [("reservasi_antrean", "id_layanan"), ("reservasi_antrean", "token_hash"),
         ("transaksi_header", "waktu_bayar")],
        [("trg_after_insert_penugasan",), ("trg_before_update_penugasan",)],
        [], [(1, "Sari")],
    ]
    return connection, cur


def test_readiness_is_read_only_by_default():
    connection, cur = ready_connection()
    assert start_server.prepare_database(connection) == [(1, "Sari")]
    assert all(call.args[0].lstrip().startswith("SELECT") for call in cur.execute.call_args_list)
    connection.commit.assert_not_called()


def test_missing_tables_cannot_be_migrated():
    connection, cur = ready_connection()
    cur.fetchall.side_effect = [[]]
    with pytest.raises(ValueError, match="Tabel dasar"):
        start_server.prepare_database(connection, migrate=True)
    connection.commit.assert_not_called()


def test_migration_is_explicit_and_ordered():
    connection, cur = ready_connection()
    start_server.prepare_database(connection, migrate=True)
    scripts = [call.args[0] for call in cur.execute.call_args_list
               if not call.args[0].lstrip().startswith("SELECT")]
    assert scripts == [(start_server.Path(start_server.__file__).parent / "sql" / name)
                       .read_text(encoding="utf-8") for name in start_server.PATCHES]
    assert connection.commit.call_count == 4
