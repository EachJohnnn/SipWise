import json
import os
import re
import time
from threading import BoundedSemaphore
from urllib.error import HTTPError
from http.client import HTTPException
from urllib.parse import quote, urlencode
from urllib.request import urlopen

from pydantic import ValidationError

from ..schemas import CocktailDetail, CocktailSummary, Ingredient

BASE_URL = "https://www.thecocktaildb.com/api/json/v1/" + quote(os.getenv("COCKTAILDB_KEY", "1"), safe="")
NETWORK_SLOTS = BoundedSemaphore(4)
REQUEST_TIMEOUT_SECONDS = 5
ALCOHOL_TYPES = {
    "alcoholic": "alcoholic",
    "non alcoholic": "non_alcoholic",
    "optional alcohol": "optional",
}


class UpstreamUnavailableError(Exception):
    """The cocktail provider could not complete the request."""


class UpstreamInvalidResponseError(Exception):
    """The cocktail provider returned data we cannot use."""


def to_summary(
    drink: dict[str, object],
    *,
    default_alcohol_type: str = "unknown",
) -> CocktailSummary:
    """Convert a TheCocktailDB drink record to a SipWise summary."""
    if not isinstance(drink, dict):
        raise UpstreamInvalidResponseError("Expected a cocktail record")

    cocktail_id = drink.get("idDrink")
    name = drink.get("strDrink")
    if not isinstance(cocktail_id, str) or not re.fullmatch(r"[0-9]{1,12}", cocktail_id.strip()):
        raise UpstreamInvalidResponseError("Cocktail record is missing a valid ID")
    if not isinstance(name, str) or not name.strip():
        raise UpstreamInvalidResponseError("Cocktail record is missing a valid name")

    classification = drink.get("strAlcoholic")
    if classification is not None and not isinstance(classification, str):
        raise UpstreamInvalidResponseError("Invalid cocktail alcohol classification")
    label = (classification or "").strip().casefold()
    alcohol_type = ALCOHOL_TYPES.get(label, "unknown") if label else default_alcohol_type

    try:
        return CocktailSummary.model_validate(
            {
                "id": cocktail_id.strip(),
                "name": name.strip(),
                "image_url": drink.get("strDrinkThumb"),
                "alcohol_type": alcohol_type,
            }
        )
    except ValidationError as exc:
        raise UpstreamInvalidResponseError("Invalid cocktail summary") from exc


def search_by_name(name: str) -> list[CocktailSummary]:
    """Return cocktail summaries for a name search."""
    name = name.strip()
    if not 1 <= len(name) <= 100:
        raise ValueError("Cocktail name must contain 1 to 100 characters")

    return [to_summary(drink) for drink in _request_drinks("search.php", {"s": name})]


def filter_by_ingredient(ingredient: str) -> list[CocktailSummary]:
    ingredient = ingredient.strip()
    if not ingredient or "," in ingredient or "\uFF0C" in ingredient:
        raise ValueError("Enter one ingredient")

    drinks = _request_drinks("filter.php", {"i": ingredient.replace(" ", "_")})
    return [to_summary(drink) for drink in drinks]


WHISKEY_NAMES = {
    "whisky", "whiskey", "scotch", "bourbon", "rye whiskey", "rye whisky",
    "blended whiskey", "blended whisky", "canadian whisky", "canadian whiskey",
    "irish whiskey", "irish whisky", "tennessee whiskey", "scotch whisky",
}


def ingredient_names(term):
    return WHISKEY_NAMES if term in {"whisky", "whiskey"} else {term}


def cache_only():
    return os.getenv("SIPWISE_CATALOG_OFFLINE") == "1"


def discover_ingredient(params, term):
    """Name and letter searches return full records. Match ingredients, never titles."""
    accepted = ingredient_names(term)
    matches = []
    for row in _request_drinks("search.php", params):
        try:
            recipe = to_detail(row)
        except UpstreamInvalidResponseError:
            continue
        if any(" ".join(i.name.casefold().split()) in accepted for i in recipe.ingredients):
            matches.append(CocktailSummary(**recipe.model_dump()))
    return matches


def filter_by_alcohol(alcoholic: bool) -> list[CocktailSummary]:
    upstream_category = "Alcoholic" if alcoholic else "Non_Alcoholic"
    alcohol_type = "alcoholic" if alcoholic else "non_alcoholic"
    drinks = _request_drinks("filter.php", {"a": upstream_category})
    # Filter responses can omit the classification because it is implied by the filter.
    summaries = [to_summary(drink, default_alcohol_type=alcohol_type) for drink in drinks]
    return [summary for summary in summaries if summary.alcohol_type == alcohol_type]


def get_random_cocktail() -> CocktailDetail:
    drinks = _request_drinks("random.php")
    if len(drinks) != 1:
        raise UpstreamInvalidResponseError("Expected one random cocktail")
    return to_detail(drinks[0])


def get_by_id(cocktail_id: str) -> CocktailDetail | None:
    """Look up one recipe by its TheCocktailDB ID."""
    drinks = _request_drinks("lookup.php", {"i": cocktail_id})
    if not drinks:
        return None

    if len(drinks) != 1:
        raise UpstreamInvalidResponseError("Expected one cocktail for an ID lookup")
    detail = to_detail(drinks[0])
    if detail.id != cocktail_id:
        raise UpstreamInvalidResponseError("TheCocktailDB returned a different cocktail ID")
    return detail


def to_detail(drink: dict[str, object]) -> CocktailDetail:
    """Convert a full drink record and keep ingredient measures in slot order."""
    summary = to_summary(drink)
    ingredients = []
    for index in range(1, 16):
        name = _optional_text(drink, f"strIngredient{index}")
        if name is not None:
            measure = _optional_text(drink, f"strMeasure{index}")
            ingredients.append(Ingredient(name=name, measure=measure))

    return CocktailDetail(
        **summary.model_dump(),
        category=_optional_text(drink, "strCategory"),
        glass=_optional_text(drink, "strGlass"),
        ingredients=ingredients,
        instructions=_optional_text(drink, "strInstructions"),
        recipe_source_url=f"https://www.thecocktaildb.com/drink/{quote(summary.id, safe='')}",
        story=None,
    )


def _optional_text(drink: dict[str, object], field: str) -> str | None:
    value = drink.get(field)
    if value is None:
        return None
    if not isinstance(value, str):
        raise UpstreamInvalidResponseError(f"Invalid cocktail field: {field}")
    return value.strip() or None


def _request_drinks(
    endpoint: str, params: dict[str, str] | None = None
) -> list[dict[str, object]]:
    if cache_only():
        raise UpstreamUnavailableError("Live access to TheCocktailDB is disabled in this session. Only cached recipes are available.")
    url = f"{BASE_URL}/{endpoint}"
    if params:
        url = f"{url}?{urlencode(params)}"
    if not NETWORK_SLOTS.acquire(timeout=2):
        raise UpstreamUnavailableError("TheCocktailDB request queue is full")
    try:
        for attempt in range(2):
            try:
                with urlopen(url, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                    raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise UpstreamInvalidResponseError("TheCocktailDB response is too large")
                payload = json.loads(raw)
                break
            except HTTPError as exc:
                if exc.code not in (500, 502, 503, 504) or attempt:
                    raise UpstreamUnavailableError("TheCocktailDB declined the request") from exc
            except (OSError, HTTPException) as exc:
                if attempt:
                    raise UpstreamUnavailableError("Could not reach TheCocktailDB") from exc
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise UpstreamInvalidResponseError("TheCocktailDB returned invalid JSON") from exc
            time.sleep(0.15)
    finally:
        NETWORK_SLOTS.release()

    if not isinstance(payload, dict) or "drinks" not in payload:
        raise UpstreamInvalidResponseError("TheCocktailDB response is missing drinks")

    drinks = payload["drinks"]
    if drinks is None or (endpoint == "filter.php" and drinks == "None"):
        return []
    if not isinstance(drinks, list):
        raise UpstreamInvalidResponseError("Expected a list of drinks from TheCocktailDB")

    return drinks
