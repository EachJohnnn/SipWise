"""Shared cache, bounded discovery queries and parallel detail lookups."""

from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore

from .. import database
from ..errors import DomainError
from ..schemas import CocktailDetail, CocktailSummary
from . import cocktail_service as provider
from .background import attach_background

WORKERS = 4
pool = ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="sipwise-recipe")
batch_slots = BoundedSemaphore(2)


def detail(cocktail_id: str) -> CocktailDetail:
    """Load verified details by ID and attach the current editorial edition."""
    recipe = database.get_cached_cocktail(cocktail_id)
    if recipe is None:
        recipe = provider.get_by_id(cocktail_id)
        if recipe is None:
            raise DomainError("Cocktail not found", 404)
        database.cache_cocktail(recipe)
    attach_background(recipe)
    return recipe


def parallel_details(ids: list[str]) -> tuple[list[CocktailDetail], list[str]]:
    """Preserve request order and report failed IDs alongside successful lookups."""
    ids = list(dict.fromkeys(ids))
    if len(ids) > 12:
        raise DomainError("At most 12 recipes per batch")
    if not batch_slots.acquire(timeout=1):
        raise provider.UpstreamUnavailableError("Recipe workers are busy. Try again.")
    try:
        futures = [(key, pool.submit(detail, key)) for key in ids]
        recipes, failed = [], []
        for key, future in futures:
            try:
                recipes.append(future.result())
            except (
                DomainError,
                provider.UpstreamUnavailableError,
                provider.UpstreamInvalidResponseError,
            ):
                failed.append(key)
        return recipes, failed
    finally:
        batch_slots.release()


def ingredient_search(ingredient: str) -> tuple[list[CocktailSummary], str | None]:
    """Supplement a sparse V1 filter with bounded, ingredient-verified discovery."""
    term = " ".join(ingredient.casefold().split())
    try:
        direct = provider.filter_by_ingredient(ingredient)
    except provider.UpstreamUnavailableError:
        matches = database.cached_ingredient_matches(term, provider.ingredient_names(term))
        if matches:
            return matches, "cached"
        raise
    database.save_discovery(term, "i", term, direct)
    found = {recipe.id: recipe for recipe in direct}
    if len(found) >= 6:
        return list(found.values()), None

    queries = [("s", term)]
    if term in {"whisky", "whiskey"}:
        queries.append(("s", "whiskey" if term == "whisky" else "whisky"))
    if term[0].isascii() and term[0].isalpha():
        queries.append(("f", term[0]))

    pending = []
    for field, query in queries:
        age, cached = database.cached_discovery(term, field, query)
        if age is not None and age < 3600:
            found.update((r.id, r) for r in cached)
        else:
            pending.append((field, query, cached))
    if not pending:
        return list(found.values()), None
    if not batch_slots.acquire(blocking=False):
        for _, _, cached in pending:
            found.update((r.id, r) for r in cached)
        return list(found.values()), "partial"

    partial = False
    try:
        requests = [
            (
                field,
                query,
                cached,
                pool.submit(provider.discover_ingredient, {field: query}, term),
            )
            for field, query, cached in pending
        ]
        for field, query, cached, future in requests:
            try:
                recipes = future.result()
                database.save_discovery(term, field, query, recipes)
            except (
                provider.UpstreamUnavailableError,
                provider.UpstreamInvalidResponseError,
            ):
                recipes = cached
                partial = True
            found.update((r.id, r) for r in recipes)
    finally:
        batch_slots.release()
    return list(found.values()), "partial" if partial else None
