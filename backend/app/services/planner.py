import json
import os
import time
from collections import Counter, OrderedDict
from dataclasses import dataclass
from datetime import date, timedelta
from http.client import HTTPException
from threading import Lock
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from ..database import connect
from ..errors import DomainError
from ..local_schemas import PlanItem, Preferences, SavePlan
from ..schemas import CocktailDetail, CocktailSummary
from . import catalog, cocktail_service as provider, journal
from .estimates import estimates


@dataclass
class Draft:
    week: date
    prefs: Preferences
    recipes: dict[str, CocktailDetail]
    expires: float


drafts = OrderedDict()
draft_lock = Lock()
KINDS = {"alcoholic": "cocktail", "non_alcoholic": "alcohol_free"}


def week_dates(week: date) -> list[date]:
    return [week + timedelta(days=i) for i in range(7)]


def empty_week(week: date) -> list[PlanItem]:
    return [
        PlanItem(date=day, type="no_drink", cocktail_id=None)
        for day in week_dates(week)
    ]


def eligible(recipe: CocktailDetail, prefs: Preferences) -> bool:
    """Apply hard limits before scoring; an unknown energy value cannot satisfy a cap."""
    if recipe.alcohol_type not in KINDS or not recipe.ingredients:
        return False
    if recipe.alcohol_type == "alcoholic" and prefs.max_alcoholic_drink_days == 0:
        return False
    names = {ing.name.casefold() for ing in recipe.ingredients}
    if names.intersection(prefs.disliked_ingredients):
        return False
    if prefs.max_kcal_per_drink is None:
        return True
    kcal, _ = estimates(recipe)
    return kcal is not None and kcal <= prefs.max_kcal_per_drink


def check(week: date, items: list[PlanItem], recipes: dict[str, CocktailDetail], prefs: Preferences) -> None:
    """Reject a week with missing dates, ineligible IDs or too many alcoholic days."""
    if sorted(i.date for i in items) != week_dates(week):
        raise DomainError("Choose each date of the selected week exactly once")
    if sum(i.type == "cocktail" for i in items) > prefs.max_alcoholic_drink_days:
        raise DomainError("This exceeds your weekly limit for days with alcohol. Adjust your planning preferences first.")
    for item in items:
        if item.type == "no_drink" and item.cocktail_id is None:
            continue
        recipe = recipes.get(item.cocktail_id)
        if (
            not recipe
            or KINDS.get(recipe.alcohol_type) != item.type
            or not eligible(recipe, prefs)
        ):
            raise DomainError(
                "The selected drink is outside the shortlist or conflicts with your alcohol, ingredient or calorie limits."
            )


def ranked_candidates(prefs):
    with connect() as db:
        rows = db.execute("""SELECT payload_json FROM cocktails WHERE is_live=1
                             ORDER BY rowid DESC LIMIT 100""")
        cache = [CocktailDetail.model_validate_json(row[0]) for row in rows]
        known = {recipe.id: recipe for recipe in cache}
        history = list(
            db.execute("""SELECT cocktail_id,rating,flavor_tags FROM drink_logs
                                     ORDER BY consumed_at DESC LIMIT 200""")
        )
    tags, ratings, liked = {}, Counter(), set(prefs.preferred_flavors)
    for row in history:
        flavors = json.loads(row["flavor_tags"])
        tags.setdefault(row["cocktail_id"], set()).update(flavors)
        if row["rating"]:
            ratings[row["cocktail_id"]] += row["rating"] - 3
            if row["rating"] >= 4:
                liked.update(flavors)
    # Top up from free discovery lists, at most 12 new details spread across sources.
    sources = [("alcohol", False)]
    if prefs.max_alcoholic_drink_days:
        sources.append(("alcohol", True))
    if prefs.available_ingredients:
        sources.append(("ingredient", prefs.available_ingredients[0]))
    keys, incomplete = [], False
    for kind, value in sources:
        try:
            matches = (
                provider.filter_by_ingredient(value)
                if kind == "ingredient"
                else provider.filter_by_alcohol(value)
            )
            keys.extend([r.id for r in matches if r.id not in known][:4])
        except (
            provider.UpstreamUnavailableError,
            provider.UpstreamInvalidResponseError,
        ):
            incomplete = True
    if keys:
        try:
            details, failed = catalog.parallel_details(keys)
            known.update({r.id: r for r in details})
            incomplete |= bool(failed)
        except provider.UpstreamUnavailableError:
            incomplete = True

    def score(recipe):
        names = {i.name.casefold() for i in recipe.ingredients}
        flavors = tags.get(recipe.id, set()) | names
        if names.intersection(
            {"lime", "lime juice", "lemon", "lemon juice", "orange juice"}
        ):
            flavors.add("citrus")
        return (
            2 * len(names.intersection(prefs.available_ingredients))
            + 2 * len(flavors.intersection(liked))
            + ratings[recipe.id]
            + 3
            * (prefs.prefer_non_alcoholic and recipe.alcohol_type == "non_alcoholic")
        )

    ordered = sorted(
        (r for r in known.values() if eligible(r, prefs)),
        key=lambda r: (-score(r), r.name),
    )
    return ordered[:16], incomplete


def model_configured():
    return bool(os.getenv("SIPWISE_LLM_BASE_URL", "").strip() and os.getenv("SIPWISE_LLM_MODEL", "").strip())


def model_items(week, prefs, recipes):
    base = os.getenv("SIPWISE_LLM_BASE_URL", "").strip().rstrip("/")
    model = os.getenv("SIPWISE_LLM_MODEL", "").strip()
    if not base or not model:
        raise DomainError("No model is configured. Recipes are ranked using your saved preferences.")
    context = {
        "dates": [str(d) for d in week_dates(week)],
        "preferences": prefs.model_dump(),
        "ranked_candidates": [
            {
                "id": r.id,
                "name": r.name,
                "type": KINDS[r.alcohol_type],
                "ingredients": [i.name for i in r.ingredients],
            }
            for r in recipes
        ],
    }
    instruction = (
        "Return a JSON object with items: seven objects with date, type, cocktail_id, reason. "
        "Use only the supplied dates and IDs, the candidate type, or no_drink with null ID. "
        "Follow all preferences and weekly limits. Give short English reasons based on the data."
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ],
    }
    headers = {"Content-Type": "application/json"}
    if key := os.getenv("SIPWISE_LLM_API_KEY"):
        headers["Authorization"] = "Bearer " + key
    request = Request(
        base + "/chat/completions", headers=headers, data=json.dumps(payload).encode()
    )
    with urlopen(request, timeout=15) as resp:
        body = json.loads(resp.read(128_001))
    output = json.loads(body["choices"][0]["message"]["content"])
    if not isinstance(output["items"], list) or len(output["items"]) != 7:
        raise DomainError("The model did not return seven days.")
    return [PlanItem.model_validate(item) for item in output["items"]]


def generate(week):
    with connect() as db:
        prefs = journal.preferences(db)
    recipes, partial = ranked_candidates(prefs)
    allowed = {r.id: r for r in recipes}
    items, status, message = [], "fallback", "No available recipes match your preferences."
    if recipes:
        try:
            proposed = model_items(week, prefs, recipes)
            check(week, proposed, allowed, prefs)
            items, status, message = (
                sorted(proposed, key=lambda i: i.date),
                "draft",
                None,
            )
        except DomainError as exc:
            message = f"{exc} You can schedule drinks manually."
        except HTTPError as exc:
            message = f"The model service returned HTTP {exc.code}. Check the provider settings. Showing rule-ranked suggestions."
        except (OSError, HTTPException):
            message = "The model service could not be reached. Showing rule-ranked suggestions."
        except (ValueError, KeyError, IndexError, TypeError):
            message = "The model could not produce a valid draft. Showing rule-ranked suggestions."
    if partial:
        message = ((message or "") + " Some catalog requests failed. Suggestions use the available recipes.").strip()
    key = uuid4().hex
    with draft_lock:
        if len(drafts) >= 128:
            drafts.popitem(last=False)
        drafts[key] = Draft(week, prefs, allowed, time.monotonic() + 1800)
    return {
        "draft_id": key,
        "week_start": week,
        "candidates": [CocktailSummary(**r.model_dump()) for r in recipes],
        "status": status,
        "items": items,
        "message": message,
    }


def read_week(db, week):
    rows = db.execute(
        """SELECT w.date,w.type,w.cocktail_id,w.reason,
        json_extract(c.payload_json,'$.name') AS cocktail_name FROM weekly_plan_items w
        LEFT JOIN cocktails c ON c.id=w.cocktail_id WHERE w.week_start=? ORDER BY w.date""",
        (str(week),),
    )
    items = [dict(row) for row in rows]
    return {"week_start": week, "items": items} if items else None


def store_week(db, week, items):
    db.executemany(
        """INSERT INTO weekly_plan_items(date,week_start,type,cocktail_id,reason)
        VALUES (?,?,?,?,?) ON CONFLICT(date) DO UPDATE SET type=excluded.type,
        cocktail_id=excluded.cocktail_id,reason=excluded.reason""",
        [(str(i.date), str(week), i.type, i.cocktail_id, i.reason) for i in items],
    )
    return read_week(db, week)


def save(data: SavePlan):
    """Validate against the draft, then recheck current limits inside the write transaction."""
    with draft_lock:
        draft = drafts.get(data.draft_id)
    if not draft or draft.expires < time.monotonic():
        raise DomainError("This draft expired. Generate a new one.", 409)
    if draft.week != data.week_start:
        raise DomainError("Draft belongs to a different week")
    check(draft.week, data.items, draft.recipes, draft.prefs)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        check(draft.week, data.items, draft.recipes, journal.preferences(db))
        return store_week(db, draft.week, data.items)


def set_day(day, key):
    if not 2 <= day.year <= 9998:
        raise DomainError("Date outside the supported calendar")
    recipe = catalog.detail(key) if key else None
    week = day - timedelta(days=day.weekday())
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        saved = read_week(db, week)
        items = empty_week(week)
        if saved:
            items = [
                PlanItem(**{k: v for k, v in row.items() if k != "cocktail_name"})
                for row in saved["items"]
            ]
        item = items[day.weekday()]
        if recipe:
            prefs = journal.preferences(db)
            if recipe.alcohol_type == "alcoholic":
                count = sum(i.type == "cocktail" for i in items if i.date != day)
                if count >= prefs.max_alcoholic_drink_days:
                    raise DomainError(
                        "This exceeds your weekly limit for days with alcohol. Adjust your planning preferences first."
                    )
            if not eligible(recipe, prefs):
                raise DomainError("This drink conflicts with your ingredient, alcohol or calorie limits.")
        item.cocktail_id, item.type, item.reason = (
            key,
            KINDS[recipe.alcohol_type] if recipe else "no_drink",
            None,
        )
        return store_week(db, week, items)
