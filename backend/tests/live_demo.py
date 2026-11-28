"""Live API acceptance run. Run from backend with python tests/live_demo.py."""

import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as client:

        def call(method, path, **kwargs):
            r = client.request(method, "/api/v1" + path, **kwargs)
            print(method, path, r.status_code)
            if r.is_error:
                print(r.text)
            r.raise_for_status()
            return r.json() if r.content else None

        matches = call("GET", "/cocktails?ingredient=Gin")
        assert matches
        first = call("GET", "/cocktails/" + matches[0]["id"])
        assert any(i["name"].casefold() == "gin" for i in first["ingredients"])
        assert first["name"] and first["image_url"] and first["instructions"]
        recipe = call("GET", "/cocktails/random")
        assert recipe["alcohol_type"] == "alcoholic"
        second = call("GET", "/cocktails/random", params={"exclude": recipe["id"]})
        assert second["id"] != recipe["id"] and second["alcohol_type"] == "alcoholic"
        negroni = call("GET", "/cocktails/11003")
        assert negroni["story"] and negroni["ingredients"]
        call("PUT", "/favorites/11003")
        assert call("GET", "/favorites")[0]["id"] == "11003"
        call(
            "POST",
            "/logs",
            json={
                "cocktail_id": "11003",
                "consumed_at": "2026-11-16T18:00:00+08:00",
                "servings": 1,
                "rating": 4,
                "flavor_tags": ["bitter"],
            },
        )
        assert call("GET", "/stats/summary?month=2026-11")["log_count"] == 1
        week = date.today() - timedelta(days=date.today().weekday())
        call(
            "PUT",
            "/preferences",
            json={"max_alcoholic_drink_days": 2, "available_ingredients": ["gin"]},
        )
        draft = call("POST", "/plans/generate", json={"week_start": str(week)})
        print(
            "Plan status:",
            draft["status"],
            "Candidate IDs:",
            [r["id"] for r in draft["candidates"]],
        )
        if os.environ.get("SIPWISE_REQUIRE_LLM") == "1":
            assert draft["status"] == "draft", draft["message"]
        items = draft["items"]
        if not items:
            assert draft["candidates"], draft["message"]
            r = draft["candidates"][0]
            kind = "cocktail" if r["alcohol_type"] == "alcoholic" else "alcohol_free"
            items = [
                {
                    "date": str(week + timedelta(days=i)),
                    "type": kind if i == 0 else "no_drink",
                    "cocktail_id": r["id"] if i == 0 else None,
                }
                for i in range(7)
            ]
        call(
            "POST",
            "/plans",
            json={
                "week_start": str(week),
                "draft_id": draft["draft_id"],
                "items": items,
            },
        )
        assert len(call("GET", "/plans", params={"week": str(week)})["items"]) == 7
        assert call("GET", "/stats/summary?month=2026-11")["log_count"] == 1


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        os.environ["SIPWISE_DB"] = str(Path(folder) / "demo.sqlite3")
        main()
