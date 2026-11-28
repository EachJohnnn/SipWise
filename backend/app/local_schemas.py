from datetime import date
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from .schemas import CocktailSummary

CocktailID = Annotated[str, StringConstraints(pattern=r"^\d{1,12}$")]
Tag = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
]


def unique(tags: list[str]) -> list[str]:
    return list(dict.fromkeys(tag.casefold() for tag in tags))


Tags = Annotated[list[Tag], Field(max_length=40), AfterValidator(unique)]
Servings = Annotated[float, Field(gt=0, le=1000, allow_inf_nan=False)]
Rating = Annotated[int, Field(strict=True, ge=1, le=5)]
Notes = Annotated[str, Field(max_length=1000)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LogInput(Input):
    cocktail_id: CocktailID
    consumed_at: AwareDatetime
    servings: Servings
    rating: Rating | None = None
    flavor_tags: Tags = Field(default_factory=list)
    notes: Notes | None = None


class LogPatch(Input):
    cocktail_id: CocktailID | None = None
    consumed_at: AwareDatetime | None = None
    servings: Servings | None = None
    rating: Rating | None = None
    flavor_tags: Tags | None = None
    notes: Notes | None = None

    @field_validator("cocktail_id", "consumed_at", "servings", "flavor_tags")
    @classmethod
    def disallow_null(cls, value):
        if value is None:
            raise ValueError("This field cannot be cleared")
        return value


class Preferences(Input):
    preferred_flavors: Tags = Field(default_factory=list)
    available_ingredients: Tags = Field(default_factory=list)
    disliked_ingredients: Tags = Field(default_factory=list)
    prefer_non_alcoholic: bool = False
    max_alcoholic_drink_days: int = Field(default=0, ge=0, le=7)
    max_kcal_per_drink: int | None = Field(default=None, gt=0)

    @field_validator("available_ingredients")
    @classmethod
    def single_ingredients(cls, entries):
        if any("," in entry or "，" in entry for entry in entries):
            raise ValueError("Supply each pantry ingredient as a separate array entry")
        return entries


class Week(Input):
    week_start: date

    @field_validator("week_start")
    @classmethod
    def monday(cls, value: date):
        if value.weekday() or not 2 <= value.year <= 9998:
            raise ValueError("Choose a Monday within the supported calendar")
        return value


class PlanItem(Input):
    date: date
    type: Literal["cocktail", "alcohol_free", "no_drink"]
    cocktail_id: CocktailID | None
    reason: Notes | None = None


class SavePlan(Week):
    draft_id: str = Field(min_length=1, max_length=64)
    items: list[PlanItem] = Field(min_length=7, max_length=7)


class DayChoice(Input):
    cocktail_id: CocktailID | None


class DrinkLog(LogInput):
    id: int
    estimated_kcal: float | None
    estimated_alcohol_grams: float | None


class ListedLog(DrinkLog):
    cocktail_name: str


class FlavorCount(BaseModel):
    tag: str
    count: int


class StatsSummary(BaseModel):
    month: str
    log_count: int
    estimated_kcal: float | None
    estimated_kcal_log_count: int
    estimated_alcohol_grams: float | None
    estimated_alcohol_log_count: int
    flavors: list[FlavorCount]


class SavedItem(PlanItem):
    cocktail_name: str | None


class SavedPlan(Week):
    items: list[SavedItem]


class PlanDraft(Week):
    draft_id: str
    status: Literal["draft", "fallback"]
    candidates: list[CocktailSummary]
    items: list[PlanItem]
    message: str | None
