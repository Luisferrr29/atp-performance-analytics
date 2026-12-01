"""Read-only queries for the two Supabase views."""

import psycopg
from psycopg.conninfo import conninfo_to_dict

from analytics import DataContractError, normalize

PLAYER_QUERY = """
    SELECT player_id, player_name AS player, country_code AS country,
           baseline_rank AS rank, surface_category AS surface, wins, losses
    FROM public.atp_top100_surface_stats
"""

NATIONALITY_QUERY = """
    SELECT country_code AS country, surface_category AS surface,
           total_wins AS wins, total_losses AS losses
    FROM public.atp_nationality_surface_stats
"""


def connection_options(dsn):
    options = conninfo_to_dict(dsn)
    if options.get("sslmode", "require") not in {"require", "verify-ca", "verify-full"}:
        raise DataContractError("Use sslmode=require, verify-ca, or verify-full for Supabase.")
    options.setdefault("sslmode", "require")
    options["connect_timeout"] = "8"
    options["application_name"] = "atp-performance-analytics"
    return options


def read_view(cursor, query, *, player=False):
    cursor.execute(query)
    columns = [column.name for column in cursor.description]
    return normalize(cursor.fetchall(), columns, player=player)


def load_views(dsn):
    """Read both views from the same PostgreSQL snapshot."""
    with psycopg.connect(**connection_options(dsn)) as connection:
        connection.read_only = True
        connection.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL statement_timeout = '12s'")
            players = read_view(cursor, PLAYER_QUERY, player=True)
            nationality = read_view(cursor, NATIONALITY_QUERY)
    return players, nationality
