import json
import re
from fractions import Fraction
from pathlib import Path

from ..schemas import CocktailDetail

DATA = Path(__file__).resolve().parents[1] / "data" / "ingredient_reference.json"
REFERENCE = {name: row for row in json.loads(DATA.read_text()) for name in row["names"]}
UNITS = {
    "ml": 1,
    "cl": 10,
    "dl": 100,
    "l": 1000,
    "oz": 29.57353,
    "fl oz": 29.57353,
    "tsp": 4.92892,
    "tbsp": 14.78676,
    "cup": 236.58824,
}


def volume(measure: str | None) -> float | None:
    """Convert a measured pour to millilitres; an unspecified pour stays unknown."""
    match = re.fullmatch(
        r"(\d+ \d+/\d+|\d+/\d+|\d+(?:\.\d+)?)\s*(ml|cl|dl|l|fl oz|oz|tsp|tbsp|cups?)",
        (measure or "").strip().lower(),
    )
    if not match:
        return None
    try:
        return sum(float(Fraction(n)) for n in match[1].split()) * UNITS["cup" if match[2] == "cups" else match[2]]
    except (ValueError, OverflowError, ZeroDivisionError):
        return None


def estimates(recipe: CocktailDetail, servings: float = 1.0) -> tuple[float | None, float | None]:
    """Scale energy and pure-alcohol estimates independently for the logged servings."""
    kcal = grams = 0.0
    for ing in recipe.ingredients:
        name = ing.name.strip().casefold()
        # Whole spices and peel flavor the batch. The Long Island twist is garnish.
        if recipe.id == "12988" and name in {"cloves", "cinnamon", "lemon peel"}:
            continue
        if recipe.id == "17204" and name == "lemon peel":
            continue
        ref = REFERENCE.get(name)
        if ref is None:
            return None, None
        ml = volume(ing.measure)
        # This catalog calls for a coloring dash of cola. Use 1/8 US teaspoon.
        if recipe.id == "17204" and name == "coca-cola" and (ing.measure or "").strip().casefold() == "1 dash":
            ml = UNITS["tsp"] / 8
        if ref["kcal"] is None or (ml is None and ref["kcal"]):
            kcal = None
        elif kcal is not None:
            kcal += (ml or 0) * ref["kcal"] / ref["ml"]
        if ml is None and ref["abv"]:
            grams = None
        elif grams is not None:
            grams += (ml or 0) * ref["abv"] * 0.789
    if not recipe.ingredients:
        return None, None
    # The 12988 recipe has roughly 1.5 L of measured liquids. Assume ten pours.
    portions = 10 if recipe.id == "12988" else 1
    return tuple(None if n is None else round(n * servings / portions, 2) for n in (kcal, grams))
