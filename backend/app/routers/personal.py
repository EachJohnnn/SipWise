from datetime import date

from fastapi import APIRouter, Response

from ..database import connect
from ..errors import DomainError
from ..local_schemas import (
    CocktailID,
    DayChoice,
    DrinkLog,
    ListedLog,
    LogInput,
    LogPatch,
    PlanDraft,
    Preferences,
    SavedPlan,
    SavePlan,
    StatsSummary,
    Week,
)
from ..schemas import CocktailSummary
from ..services import journal, planner

router = APIRouter(tags=["personal"])


@router.get("/favorites")
def favorites() -> list[CocktailSummary]:
    return journal.favorites()


@router.put("/favorites/{cocktail_id}", status_code=204)
def add_favorite(cocktail_id: CocktailID):
    journal.favorite(cocktail_id, True)
    return Response(status_code=204)


@router.delete("/favorites/{cocktail_id}", status_code=204)
def remove_favorite(cocktail_id: CocktailID):
    journal.favorite(cocktail_id, False)
    return Response(status_code=204)


@router.get("/logs")
def logs(month: str) -> list[ListedLog]:
    return journal.logs(month)


@router.post("/logs", status_code=201)
def log(data: LogInput) -> DrinkLog:
    return journal.write_log(data)


@router.patch("/logs/{log_id}")
def edit_log(log_id: int, data: LogPatch) -> DrinkLog:
    return journal.write_log(data, log_id)


@router.delete("/logs/{log_id}", status_code=204)
def delete_log(log_id: int):
    journal.delete_log(log_id)
    return Response(status_code=204)


@router.get("/stats/summary")
def stats(month: str) -> StatsSummary:
    return journal.stats(month)


@router.get("/preferences")
def preferences() -> Preferences:
    with connect() as db:
        return journal.preferences(db)


@router.put("/preferences")
def preferences_update(data: Preferences) -> Preferences:
    return journal.save_preferences(data)


@router.get("/plans/provider")
def plan_provider() -> dict[str, bool]:
    return {"configured": planner.model_configured()}


@router.post("/plans/generate")
def generate(data: Week) -> PlanDraft:
    return planner.generate(data.week_start)


@router.post("/plans")
def save(data: SavePlan) -> SavedPlan:
    return planner.save(data)


@router.get("/plans")
def plans(week: date) -> SavedPlan | None:
    if week.weekday():
        raise DomainError("Choose the Monday of the week")
    with connect() as db:
        return planner.read_week(db, week)


@router.put("/plans/days/{day}")
def set_day(day: date, data: DayChoice) -> SavedPlan:
    return planner.set_day(day, data.cocktail_id)
