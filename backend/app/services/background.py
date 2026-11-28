"""Attach current editorial material to normalized recipes, including older cache rows."""

import json
from functools import lru_cache
from pathlib import Path

from ..schemas import BackgroundNote, CocktailDetail, Story

DATA = Path(__file__).resolve().parents[1] / "data"


@lru_cache(maxsize=4)
def _read_edition(path: Path, modified_ns: int):
    return json.loads(path.read_text(encoding="utf-8"))


def _edition(filename: str):
    path = DATA / filename
    return _read_edition(path, path.stat().st_mtime_ns)


def _context(recipe: CocktailDetail) -> BackgroundNote | None:
    notes = _edition("cocktail_context.json")
    if related := notes["related"].get(recipe.id):
        return BackgroundNote(kind="related", **related)

    names = {" ".join(i.name.casefold().split()) for i in recipe.ingredients}
    for entry in notes["ingredients"]:
        if names.intersection(entry["names"]):
            return BackgroundNote(kind="ingredient", **entry["note"])

    # Report only facts present in the source record. A sparse record may have none.
    ingredients = list(dict.fromkeys(i.name for i in recipe.ingredients))
    if not ingredients:
        return None
    examples = ", ".join(ingredients[:2])
    if len(ingredients) == 2:
        examples = " and ".join(ingredients)
    if len(ingredients) > 2:
        summary = f"The recipe lists {len(ingredients)} distinct ingredients, including {examples}."
    else:
        summary = f"The catalog lists {examples} for this drink."
    if recipe.glass:
        summary += f" Its suggested glassware is {recipe.glass.lower()}."
    return BackgroundNote(kind="recipe", title="What the recipe records", summary=summary,
                          source_title="TheCocktailDB · " + recipe.name, source_url=recipe.recipe_source_url)


def attach_background(recipe: CocktailDetail) -> None:
    story = _edition("cocktail_stories.json").get(recipe.id)
    recipe.story = Story.model_validate(story) if story else None
    recipe.background_note = None if story else _context(recipe)
