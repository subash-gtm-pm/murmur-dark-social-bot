"""DuckDB marts. SQL files run in filename order, dbt-style, without a dbt runtime."""

from murmur.warehouse.runner import MARTS, query_mart, rebuild_warehouse

__all__ = ["MARTS", "query_mart", "rebuild_warehouse"]
