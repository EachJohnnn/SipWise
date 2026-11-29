import json
import re
from collections import Counter
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from ..database import connect
from ..errors import DomainError
from ..local_schemas import LogInput, LogPatch, Preferences
from ..schemas import CocktailDetail, CocktailSummary
from . import catalog
from .estimates import estimates

ZONE = ZoneInfo("Asia/Shanghai")


def favorites() -> list[CocktailSummary]:
    with connect() as db:
        rows = db.execute("""SELECT payload_json FROM favorites JOIN cocktails ON id=cocktail_id
                             ORDER BY created_at DESC, cocktail_id""")
        return [CocktailSummary.model_validate_json(row[0]) for row in rows]


def favorite(key: str, keep: bool) -> None:
    if keep:
        catalog.detail(key)
    with connect() as db:
        if keep:
            db.execute(
                "INSERT OR IGNORE INTO favorites(cocktail_id) VALUES (?)", (key,)
            )
        else:
            db.execute("DELETE FROM favorites WHERE cocktail_id=?", (key,))


def preferences(db):
    row = db.execute("SELECT payload FROM user_preferences WHERE id=1").fetchone()
    return Preferences.model_validate_json(row[0]) if row else Preferences()


def save_preferences(prefs):
    with connect() as db:
        db.execute(
            """INSERT INTO user_preferences VALUES (1, ?)
                      ON CONFLICT(id) DO UPDATE SET payload=excluded.payload""",
            (prefs.model_dump_json(),),
        )
    return prefs


def utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def month_bounds(month: str) -> tuple[str, str]:
    """Translate a Shanghai calendar month to a half-open UTC range for SQL."""
    if (
        not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month)
        or not 2 <= int(month[:4]) <= 9998
    ):
        raise DomainError("Use a calendar month in YYYY-MM format")
    start = datetime.fromisoformat(month + "-01").replace(tzinfo=ZONE)
    year, next_month = divmod(start.month, 12)
    end = start.replace(year=start.year + year, month=next_month + 1)
    return utc(start), utc(end)


def unpack(row):
    if row is None:
        raise DomainError("Log not found", 404)
    return {**dict(row), "flavor_tags": json.loads(row["flavor_tags"])}


def logs(month):
    with connect() as db:
        rows = db.execute(
            """SELECT l.*, json_extract(c.payload_json,'$.name') AS cocktail_name
            FROM drink_logs l JOIN cocktails c ON c.id=l.cocktail_id
            WHERE consumed_at >= ? AND consumed_at < ? ORDER BY consumed_at DESC, l.id DESC""",
            month_bounds(month),
        )
        return [unpack(row) for row in rows]


def write_log(data: LogInput | LogPatch, log_id=None):
    recipe = catalog.detail(data.cocktail_id) if data.cocktail_id else None
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if log_id is not None:
            old = unpack(
                db.execute("SELECT * FROM drink_logs WHERE id=?", (log_id,)).fetchone()
            )
            merged = {key: old[key] for key in LogInput.model_fields}
            data = LogInput(**{**merged, **data.model_dump(exclude_unset=True)})
            if recipe is None:
                recipe = catalog.detail(data.cocktail_id)
        kcal, grams = estimates(recipe, data.servings)
        values = (
            data.cocktail_id,
            utc(data.consumed_at),
            data.servings,
            data.rating,
            json.dumps(data.flavor_tags),
            data.notes,
            kcal,
            grams,
        )
        if log_id is None:
            log_id = db.execute(
                """INSERT INTO drink_logs(cocktail_id,consumed_at,servings,rating,
                flavor_tags,notes,estimated_kcal,estimated_alcohol_grams) VALUES (?,?,?,?,?,?,?,?)""",
                values,
            ).lastrowid
        else:
            db.execute(
                """UPDATE drink_logs SET cocktail_id=?,consumed_at=?,servings=?,rating=?,
                flavor_tags=?,notes=?,estimated_kcal=?,estimated_alcohol_grams=? WHERE id=?""",
                (*values, log_id),
            )
        return unpack(
            db.execute("SELECT * FROM drink_logs WHERE id=?", (log_id,)).fetchone()
        )


def backfill_estimates() -> None:
    """Fill missing derived values from local recipes in one transaction."""
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute(
            """SELECT l.id, l.servings, l.estimated_kcal, l.estimated_alcohol_grams,
                      c.payload_json
               FROM drink_logs l JOIN cocktails c ON c.id=l.cocktail_id
               WHERE l.estimated_kcal IS NULL OR l.estimated_alcohol_grams IS NULL"""
        ).fetchall()
        for row in rows:
            try:
                recipe = CocktailDetail.model_validate_json(row["payload_json"])
            except ValidationError:
                continue
            kcal, grams = estimates(recipe, row["servings"])
            if ((row["estimated_kcal"] is None and kcal is not None)
                    or (row["estimated_alcohol_grams"] is None and grams is not None)):
                db.execute(
                    """UPDATE drink_logs
                       SET estimated_kcal=COALESCE(estimated_kcal, ?),
                           estimated_alcohol_grams=COALESCE(estimated_alcohol_grams, ?)
                       WHERE id=?""",
                    (kcal, grams, row["id"]),
                )


def delete_log(log_id):
    with connect() as db:
        if not db.execute("DELETE FROM drink_logs WHERE id=?", (log_id,)).rowcount:
            raise DomainError("Log not found", 404)


def stats(month):
    rows = logs(month)
    tags = Counter(tag for row in rows for tag in row["flavor_tags"])
    result = {
        "month": month,
        "log_count": len(rows),
        "flavors": [{"tag": k, "count": v} for k, v in tags.most_common()],
    }
    for field, count in (
        ("estimated_kcal", "estimated_kcal_log_count"),
        ("estimated_alcohol_grams", "estimated_alcohol_log_count"),
    ):
        known = [r[field] for r in rows if r[field] is not None]
        result.update(
            {field: round(sum(known), 2) if known else None, count: len(known)}
        )
    return result
