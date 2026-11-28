import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from .schemas import CocktailDetail, CocktailSummary

APP_DIR = Path(__file__).resolve().parent
DATABASE_PATH = Path(os.environ.get("SIPWISE_DB", APP_DIR.parent / "var" / "sipwise.sqlite3"))


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Commit a successful unit of work or roll it back, then close the connection."""
    with closing(sqlite3.connect(DATABASE_PATH, timeout=8)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        with connection:
            yield connection


def initialize() -> None:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS cocktails "
            "(id TEXT PRIMARY KEY NOT NULL, payload_json TEXT NOT NULL, "
            "is_live INTEGER NOT NULL DEFAULT 0)"
        )
        columns = connection.execute("PRAGMA table_info(cocktails)").fetchall()
        if not any(column[1] == "is_live" for column in columns):
            # Existing starter rows become cache misses until replaced by live data.
            connection.execute(
                "ALTER TABLE cocktails ADD COLUMN is_live INTEGER NOT NULL DEFAULT 0"
            )

        for ddl in (APP_DIR / "data" / "local_schema.sql").read_text().split(";"):
            if ddl.strip():
                connection.execute(ddl)


def get_cached_cocktail(cocktail_id: str) -> CocktailDetail | None:
    with connect() as connection:
        row = connection.execute(
            "SELECT payload_json FROM cocktails WHERE id = ? AND is_live = 1",
            (cocktail_id,),
        ).fetchone()
    if row is None:
        return None
    return CocktailDetail.model_validate_json(row[0])


def cache_cocktail(recipe: CocktailDetail) -> None:
    with connect() as connection:
        connection.execute(
            "INSERT INTO cocktails (id, payload_json, is_live) VALUES (?, ?, 1) "
            "ON CONFLICT (id) DO UPDATE SET payload_json = excluded.payload_json, is_live = 1",
            (recipe.id, recipe.model_dump_json()),
        )

def cached_discovery(term: str, field: str, query: str) -> tuple[int | None, list[CocktailSummary]]:
    """Return age in seconds and verified matches; discard snapshots older than a week."""
    with connect() as db:
        row = db.execute(
            "SELECT unixepoch() - checked_at AS age, summaries FROM ingredient_discovery "
            "WHERE term=? AND field=? AND query=?", (term, field, query),
        ).fetchone()
    if row is None or row["age"] > 7 * 86400:
        return None, []
    return row["age"], [CocktailSummary.model_validate(item) for item in json.loads(row["summaries"])]


def save_discovery(term: str, field: str, query: str, recipes: list[CocktailSummary]) -> None:
    payload = json.dumps([r.model_dump() for r in recipes])
    with connect() as db:
        db.execute(
            "INSERT INTO ingredient_discovery VALUES (?, ?, ?, unixepoch(), ?) "
            "ON CONFLICT(term, field, query) DO UPDATE SET "
            "checked_at=excluded.checked_at, summaries=excluded.summaries",
            (term, field, query, payload),
        )
        db.execute(
            "DELETE FROM ingredient_discovery WHERE rowid IN "
            "(SELECT rowid FROM ingredient_discovery ORDER BY checked_at DESC, rowid DESC LIMIT -1 OFFSET 192)"
        )

def cached_ingredient_matches(term, names):
    """Prefer recipes with local details, then add recent verified search summaries."""
    with connect() as db:
        details = db.execute(
            """SELECT c.payload_json FROM cocktails c WHERE c.is_live=1 AND EXISTS (
                   SELECT 1 FROM json_each(c.payload_json, '$.ingredients') i
                   WHERE lower(trim(json_extract(i.value, '$.name'))) IN (SELECT value FROM json_each(?))
               ) ORDER BY json_extract(c.payload_json, '$.name') COLLATE NOCASE""",
            (json.dumps(sorted(names)),),
        )
        results = {}
        for row in details:
            summary = CocktailSummary.model_validate_json(row[0])
            results[summary.id] = summary
        snapshots = db.execute(
            "SELECT summaries FROM ingredient_discovery WHERE term=? AND checked_at >= unixepoch()-604800 "
            "ORDER BY checked_at DESC", (term,),
        )
        for snapshot in snapshots:
            for item in json.loads(snapshot[0]):
                summary = CocktailSummary.model_validate(item)
                results.setdefault(summary.id, summary)
    return list(results.values())
