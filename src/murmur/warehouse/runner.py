"""Execute staged SQL models against the operational SQLite database."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb

from murmur.config import Settings
from murmur.errors import WarehouseMissing

SQL_DIR = Path(__file__).parent / "sql"

MARTS: tuple[str, ...] = (
    "mart_survey_funnel",
    "mart_mismatch_matrix",
    "mart_channel_economics",
    "mart_software_economics",
    "mart_source_leaderboard",
    "mart_hybrid_opportunities",
    "mart_hidden_dark_social",
)


def rebuild_warehouse(settings: Settings) -> None:
    """Replace the warehouse file so a partial rebuild cannot mix old marts.

    DuckDB attaches SQLite read-only. Stop Streamlit first; it holds the file.
    """
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    if settings.warehouse_path.exists():
        settings.warehouse_path.unlink()
    con = duckdb.connect(str(settings.warehouse_path))
    try:
        sqlite_path = settings.sqlite_path.as_posix().replace("'", "''")
        con.execute(f"ATTACH '{sqlite_path}' AS oltp (TYPE SQLITE)")
        for path in sorted(SQL_DIR.glob("*.sql")):
            con.execute(path.read_text(encoding="utf-8"))
    finally:
        con.close()


def query_mart(settings: Settings, name: str) -> list[dict[str, Any]]:
    if name not in MARTS:
        raise KeyError(name)
    if not settings.warehouse_path.exists():
        raise WarehouseMissing()
    con = duckdb.connect(str(settings.warehouse_path), read_only=True)
    try:
        cursor = con.execute(f"SELECT * FROM {name}")
        columns = [item[0] for item in cursor.description]
        return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
    finally:
        con.close()
