from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg
from psycopg.conninfo import make_conninfo
import pytest

import database
from analytics import DataContractError


def test_connection_defaults_to_tls_and_preserves_certificate_verification():
    assert database.connection_options("host=example.invalid")["sslmode"] == "require"
    options = database.connection_options("host=example.invalid sslmode=verify-full sslrootcert=/cert.pem")
    assert options["sslmode"] == "verify-full"
    assert options["sslrootcert"] == "/cert.pem"


def test_insecure_tls_setting_is_rejected():
    with pytest.raises(DataContractError, match="sslmode"):
        database.connection_options("host=example.invalid sslmode=disable")


@pytest.fixture
def postgres_server(monkeypatch, pytestconfig):
    cache_dir = pytestconfig.cache.mkdir("postgres")
    socket_root = Path("/tmp")
    # pgserver uses the data directory for its socket when the path is short enough.
    # Keep its XDG lock directory separate because some systems reject /tmp for XDG.
    with (
        TemporaryDirectory(dir=cache_dir) as runtime,
        TemporaryDirectory(prefix="atp-pg-", dir=socket_root if socket_root.is_dir() else None) as data_dir,
    ):
        monkeypatch.setenv("XDG_RUNTIME_DIR", runtime)
        pgserver = pytest.importorskip("pgserver")
        with pgserver.get_server(Path(data_dir) / "pg", cleanup_mode="delete") as server:
            yield server


def test_queries_run_against_postgresql_with_select_only_grants(postgres_server, monkeypatch):
    server = postgres_server
    with psycopg.connect(server.get_uri()) as connection:
        connection.execute("""
            CREATE VIEW public.atp_top100_surface_stats AS
            SELECT 9 AS baseline_rank, 11 AS player_id, 'Fixture Player' AS player_name,
                   'AAA' AS country_code, 'Clay' AS surface_category,
                   4 AS wins, 1 AS losses, 5 AS matches_played, 80.0 AS win_percentage;
            CREATE VIEW public.atp_nationality_surface_stats AS
            SELECT 'AAA' AS country_code, 'Clay' AS surface_category, 1 AS total_players,
                   1 AS active_players, 4 AS total_wins, 1 AS total_losses,
                   5 AS total_matches, 80.0 AS win_percentage;
            CREATE ROLE atp_test_reader LOGIN;
            GRANT USAGE ON SCHEMA public TO atp_test_reader;
            GRANT SELECT ON public.atp_top100_surface_stats,
                            public.atp_nationality_surface_stats TO atp_test_reader;
        """)

    original_read_view = database.read_view
    statements = []

    def verify_transaction(cursor, query, *, player=False):
        assert cursor.execute("SHOW transaction_read_only").fetchone() == ("on",)
        assert cursor.execute("SHOW transaction_isolation").fetchone() == ("repeatable read",)
        assert cursor.execute("SELECT current_user").fetchone() == ("atp_test_reader",)
        statements.append(query)
        return original_read_view(cursor, query, player=player)

    monkeypatch.setattr(database, "read_view", verify_transaction)
    players, countries = database.load_views(make_conninfo(server.get_uri(), user="atp_test_reader"))

    assert statements == [database.PLAYER_QUERY, database.NATIONALITY_QUERY]
    assert players.loc[0, ["player_id", "rank", "played"]].tolist() == ["11", 9, 5]
    assert countries.loc[0, "win_rate"] == pytest.approx(0.8)
