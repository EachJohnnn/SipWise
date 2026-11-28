import random
from typing import Annotated

from fastapi import APIRouter, Query, Response

from ..database import cache_cocktail
from ..errors import DomainError
from ..local_schemas import CocktailID
from ..schemas import CocktailDetail, CocktailSummary
from ..services import catalog, cocktail_service as provider

router = APIRouter(prefix="/cocktails", tags=["cocktails"])


@router.get("/search", response_model=list[CocktailSummary])
def search(
    name: Annotated[str, Query(min_length=1, max_length=100)],
    alcoholic: bool | None = None,
):
    if not name.strip():
        raise DomainError("Enter a cocktail name")
    rows = provider.search_by_name(name)
    if alcoholic is None:
        return rows
    kind = "alcoholic" if alcoholic else "non_alcoholic"
    return [r for r in rows if r.alcohol_type == kind]


@router.get("", response_model=list[CocktailSummary])
def filter_cocktails(
    response: Response,
    ingredient: Annotated[str | None, Query(max_length=100)] = None,
    alcoholic: bool | None = None,
):
    if ingredient is not None:
        if not ingredient.strip() or "," in ingredient or "\uff0c" in ingredient:
            raise DomainError("Enter one ingredient, such as Gin")
        rows, coverage = catalog.ingredient_search(ingredient)
        if coverage:
            response.headers["X-SipWise-Search-Coverage"] = coverage
        if alcoholic is None:
            return rows
        if coverage == "cached":
            kind = "alcoholic" if alcoholic else "non_alcoholic"
            return [r for r in rows if r.alcohol_type == kind]
        # Optional intersection covers only the IDs returned by both free V1 lists.
        allowed = {r.id for r in provider.filter_by_alcohol(alcoholic)}
        return [
            r.model_copy(
                update={"alcohol_type": "alcoholic" if alcoholic else "non_alcoholic"}
            )
            for r in rows
            if r.alcohol_type == ("alcoholic" if alcoholic else "non_alcoholic")
            or (r.alcohol_type == "unknown" and r.id in allowed)
        ]
    if alcoholic is not None:
        return provider.filter_by_alcohol(alcoholic)
    raise DomainError("Choose an ingredient or an alcohol classification")


@router.get("/batch")
def batch(ids: Annotated[list[CocktailID], Query(min_length=1, max_length=12)]):
    recipes, failed = catalog.parallel_details(ids)
    return {"recipes": recipes, "failed_ids": failed}


@router.get("/random", response_model=CocktailDetail)
def random_cocktail(exclude: CocktailID | None = None):
    for _ in range(3):
        try:
            recipe = provider.get_random_cocktail()
        except (
            provider.UpstreamUnavailableError,
            provider.UpstreamInvalidResponseError,
        ):
            # The transport already handled transient retries. Try the independent list.
            break
        if recipe.alcohol_type == "alcoholic" and recipe.id != exclude:
            cache_cocktail(recipe)
            return catalog.detail(recipe.id)
    choices = [r.id for r in provider.filter_by_alcohol(True) if r.id != exclude]
    for key in random.sample(choices, min(3, len(choices))):
        try:
            recipe = catalog.detail(key)
        except (
            DomainError,
            provider.UpstreamUnavailableError,
            provider.UpstreamInvalidResponseError,
        ):
            continue
        if recipe.alcohol_type == "alcoholic":
            return recipe
    raise provider.UpstreamUnavailableError(
        "No different alcoholic recipe available. Try again."
    )


@router.get("/{cocktail_id}", response_model=CocktailDetail)
def detail(cocktail_id: CocktailID):
    return catalog.detail(cocktail_id)
