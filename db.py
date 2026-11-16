"""PostgreSQL connections and explicit, parameterized ScreenShelf queries."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / ".dependencies"))
import psycopg
from psycopg.rows import dict_row

def connect():
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return psycopg.connect(database_url, connect_timeout=5, row_factory=dict_row,
                               options="-c search_path=screenshelf,pg_catalog")
    return psycopg.connect(
        host=os.getenv("PGHOST", "127.0.0.1"), port=os.getenv("PGPORT", "5432"),
        dbname=os.getenv("PGDATABASE", "screenshelf"), user=os.getenv("PGUSER", "postgres"),
        password=os.getenv("PGPASSWORD"), connect_timeout=5, row_factory=dict_row,
        options="-c search_path=screenshelf,pg_catalog",
    )

CATALOG = """
SELECT c.*, w.status AS watch_status, w.last_episode_id
FROM catalog c LEFT JOIN watchlist_entry w
ON w.title_id=c.title_id AND w.user_id=%s
ORDER BY c.name
"""

def catalog(connection, user_id):
    return connection.execute(CATALOG, (user_id,)).fetchall()
