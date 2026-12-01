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


def test_launcher_never_prompts_for_owner_or_employee_accounts(monkeypatch):
    import uvicorn
    connection = MagicMock()
    monkeypatch.setenv("DATABASE_URL", "test-dsn")
    monkeypatch.setattr("sys.argv", ["start_server.py"])
    monkeypatch.setattr(start_server, "database_dsn", lambda: "test-dsn")
    monkeypatch.setattr(start_server.psycopg2, "connect", lambda *a, **kw: connection)
    monkeypatch.setattr(start_server, "prepare_database", lambda *a: [(2, "Siska")])
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("No CLI account setup"))
    monkeypatch.setattr(start_server, "getpass", lambda _: pytest.fail("No CLI account password"))
    run = MagicMock()
    monkeypatch.setattr(uvicorn, "run", run)
    assert start_server.main() == 0
    run.assert_called_once_with("salon_pos.api:app", host="127.0.0.1", port=8000)
    connection.close.assert_called_once()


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
    cur.fetchone.side_effect = [("public",), (True,), (True,), (1,)]
    cur.fetchall.side_effect = [
        [(name,) for name in start_server.BASE_TABLES],
        [("detail_penugasan", "feedback"), ("reservasi_antrean", "unhandled"),
         ("transaksi_header", "checkout_selesai"), ("transaksi_header", "live"), ("reservasi_antrean", "id_layanan"), ("reservasi_antrean", "token_hash"),
         ("transaksi_header", "waktu_bayar"), ("app_users", "password_hash"), ("app_sessions", "expires_at"), ("karyawan_libur", "tanggal"), ("karyawan_libur", "diajukan_pada"), ("history_edits", "sebelum"), ("reservasi_antrean", "alasan_tidak_terlayani"), ("detail_penugasan", "edit_version")],
        [("trg_after_insert_penugasan",), ("trg_before_update_penugasan",)],
        [], [(1, "Sari")],
    ]
    return connection, cur


def test_readiness_is_read_only_by_default():
    connection, cur = ready_connection()
    assert start_server.prepare_database(connection) == [(1, "Sari")]
    assert all(call.args[0].lstrip().startswith("SELECT") for call in cur.execute.call_args_list)
    connection.commit.assert_not_called()


def test_uncovered_service_warns_without_hiding_it_or_blocking_server(capsys):
    connection,cur = ready_connection()
    results = list(cur.fetchall.side_effect)
    results[3] = [("Layanan baru",)]
    cur.fetchall.side_effect = results
    assert start_server.prepare_database(connection) == [(1,"Sari")]
    assert "Layanan baru" in capsys.readouterr().out


def test_owner_can_start_server_and_add_first_service(capsys):
    connection,cur = ready_connection()
    cur.fetchone.side_effect = [("public",),(True,),(True,),(0,)]
    assert start_server.prepare_database(connection) == [(1,"Sari")]
    assert "Management > Layanan" in capsys.readouterr().out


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
    assert connection.commit.call_count == len(start_server.PATCHES)
