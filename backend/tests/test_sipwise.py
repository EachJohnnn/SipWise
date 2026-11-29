"""API tests use real FastAPI and SQLite. Only upstream HTTP responses are simulated."""

import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import date, timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from app import database
from app.main import app
from app.services import background, cocktail_service as provider, estimates, planner


WEEK = date(2026, 11, 16)
BASE = "/api/v1"


def drink(key="11003", name="Negroni", kind="Alcoholic"):
    return {
        "idDrink": key,
        "strDrink": name,
        "strAlcoholic": kind,
        "strDrinkThumb": "https://example.test/drink.jpg",
        "strCategory": "Ordinary Drink",
        "strGlass": "Old-fashioned glass",
        "strInstructions": "Stir.",
        "strIngredient1": "Gin",
        "strMeasure1": "1 oz",
        "strIngredient3": "Campari",
        "strMeasure3": "1 oz",
        "strIngredient4": "Sweet Vermouth",
        "strMeasure4": "1 oz",
    }


def response(data):
    return io.BytesIO(json.dumps(data).encode())


class SipWiseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.sqlite3"
        self.enterContext(patch.object(database, "DATABASE_PATH", self.path))
        self.enterContext(
            patch.dict(
                os.environ, {"SIPWISE_LLM_MODEL": "", "SIPWISE_LLM_BASE_URL": ""}
            )
        )
        self.rows = {
            r["idDrink"]: r
            for r in [
                drink(),
                drink("11007", "Margarita"),
                drink("200", "Lime water", "Non alcoholic"),
                drink("300", "Optional", "Optional alcohol"),
            ]
        }
        self.rows["200"].update(
            strIngredient1="Water", strIngredient3=None, strIngredient4=None
        )
        self.requests = []
        self.randoms = ["11003"]
        self.mock = self.enterContext(
            patch.object(provider, "urlopen", side_effect=self.upstream)
        )
        self.client = self.enterContext(TestClient(app))
        with planner.draft_lock:
            planner.drafts.clear()

    def upstream(self, url, timeout):
        self.requests.append(url)
        parsed = urlparse(url)
        q = parse_qs(parsed.query)
        records = list(self.rows.values())
        if parsed.path.endswith("/lookup.php"):
            records = [r for r in records if r["idDrink"] == q["i"][0]]
        elif parsed.path.endswith("/search.php"):
            if "s" in q:
                records = [
                    r for r in records if q["s"][0].lower() in r["strDrink"].lower()
                ]
            else:
                records = [
                    r for r in records if r["strDrink"].lower().startswith(q["f"][0])
                ]
        elif parsed.path.endswith("/filter.php"):
            if "i" in q:
                records = [
                    r
                    for r in records
                    if r["strIngredient1"].lower() == q["i"][0].lower()
                ]
            else:
                records = [
                    r
                    for r in records
                    if r["strAlcoholic"].casefold()
                    == q["a"][0].replace("_", " ").casefold()
                ]
            records = [
                {
                    k: v
                    for k, v in r.items()
                    if k in ("idDrink", "strDrink", "strDrinkThumb")
                }
                for r in records
            ]
        elif parsed.path.endswith("/random.php"):
            records = [
                self.rows[
                    self.randoms.pop(0) if len(self.randoms) > 1 else self.randoms[0]
                ]
            ]
        else:
            self.fail(url)
        return response({"drinks": records or None})

    def api(self, method, path, status=200, **kwargs):
        r = self.client.request(method, BASE + path, **kwargs)
        self.assertEqual(r.status_code, status, r.text)
        return r.json() if r.content else None

    def prefs(self, days=2, **kwargs):
        return self.api(
            "PUT", "/preferences", json={"max_alcoholic_drink_days": days, **kwargs}
        )

    def draft(self):
        return self.api("POST", "/plans/generate", json={"week_start": str(WEEK)})

    def items(self, key="11003"):
        return [
            {
                "date": str(WEEK + timedelta(days=i)),
                "type": "cocktail" if i == 0 else "no_drink",
                "cocktail_id": key if i == 0 else None,
            }
            for i in range(7)
        ]

    def test_live_transport_mapping_and_cache(self):
        rows = self.api("GET", "/cocktails?ingredient=Gin")
        self.assertEqual(rows[0]["name"], "Negroni")
        self.assertTrue(rows[0]["image_url"])
        self.assertTrue(any("filter.php?i=Gin" in url for url in self.requests))
        self.rows["11003"]["strMeasure3"] = " "
        recipe = self.api("GET", "/cocktails/11003")
        self.assertEqual(
            [i["measure"] for i in recipe["ingredients"]], ["1 oz", None, "1 oz"]
        )
        self.assertEqual(recipe["category"], "Ordinary Drink")
        self.assertEqual(recipe["alcohol_type"], "alcoholic")
        self.assertTrue(
            recipe["instructions"] and recipe["glass"] and recipe["story"]["source_url"]
        )
        self.assertEqual(self.api("GET", "/cocktails/11003"), recipe)
        self.assertEqual(sum("lookup.php" in url for url in self.requests), 1)
        self.assertIn("Daisy", self.api("GET", "/cocktails/11007")["story"]["summary"])

    def test_empty_validation_encoding_and_classification(self):
        self.assertEqual(self.api("GET", "/cocktails/search?name=missing"), [])
        self.assertEqual(
            self.api("GET", "/cocktails", params={"ingredient": "A & B"}), []
        )
        self.assertTrue(any("i=A_%26_B" in url for url in self.requests))
        self.assertEqual(
            [r["id"] for r in self.api("GET", "/cocktails?alcoholic=false")], ["200"]
        )
        self.api("GET", "/cocktails?ingredient=Gin,Lime", 422)
        self.api("GET", "/cocktails/search?name=%20", 422)
        self.api("GET", "/cocktails/999", 404)
        self.api(
            "GET", "/cocktails/batch", 422, params=[("ids", str(i)) for i in range(13)]
        )

    def test_retry_timeout_and_invalid_response(self):
        calls = iter([TimeoutError()])

        def transient(*args, **kwargs):
            error = next(calls, None)
            if error:
                raise error
            return response({"drinks": None})

        self.mock.side_effect = transient
        self.assertEqual(self.api("GET", "/cocktails?ingredient=Gin"), [])
        self.mock.side_effect = TimeoutError()
        self.assertEqual(
            self.api("GET", "/cocktails?ingredient=Gin", 503)["error"]["code"],
            "UPSTREAM_UNAVAILABLE",
        )
        self.mock.side_effect = lambda *a, **kw: io.BytesIO(b"{bad")
        self.assertEqual(
            self.api("GET", "/cocktails?ingredient=Gin", 502)["error"]["code"],
            "UPSTREAM_INVALID_RESPONSE",
        )
        self.mock.side_effect = lambda *a, **kw: response({"drinks": [drink("11007")]})
        self.api("GET", "/cocktails/11003", 502)

    def test_sparse_ingredient_search_verifies_slots_and_deduplicates(self):
        def send(url, timeout):
            q = parse_qs(urlparse(url).query)
            if "i" in q:
                rows = [drink("101", "Gin Punch")]
            else:
                rows = [
                    drink("101", "Gin Punch"),
                    drink("102", "Garden Fizz"),
                    {**drink("103", "Gin in the title"), "strIngredient1": "Ginger"},
                ]
            return response({"drinks": rows})

        self.mock.side_effect = send
        self.assertEqual(
            [r["id"] for r in self.api("GET", "/cocktails?ingredient=Gin")],
            ["101", "102"],
        )
        for term in ("whisky", "whiskey"):
            self.mock.side_effect = lambda url, timeout: response(
                {
                    "drinks": [
                        {**drink("111", "Sour"), "strIngredient1": "Blended whiskey"},
                        {**drink("112", "Soda"), "strIngredient1": "Ginger ale"},
                    ]
                    if "search.php" in url
                    else []
                }
            )
            self.assertEqual(
                [
                    r["id"]
                    for r in self.api("GET", "/cocktails", params={"ingredient": term})
                ],
                ["111"],
            )

    def test_discovery_cache_refresh_and_transient_failure(self):
        self.rows["111"] = drink("111", "Gin Sour")
        first = self.api("GET", "/cocktails?ingredient=Gin")
        self.assertIn("111", [r["id"] for r in first])
        self.requests.clear()
        self.assertEqual(self.api("GET", "/cocktails?ingredient=gin"), first)
        self.assertEqual(len(self.requests), 1)
        with database.connect() as db:
            db.execute("UPDATE ingredient_discovery SET checked_at=checked_at-3700")
        self.mock.side_effect = lambda url, timeout: (
            response({"drinks": [drink()]})
            if "filter.php" in url
            else response({"invalid": True})
        )
        result = self.client.get(BASE + "/cocktails?ingredient=Gin")
        self.assertEqual(result.headers["X-SipWise-Search-Coverage"], "partial")
        self.assertIn("111", [r["id"] for r in result.json()])

    def test_offline_ingredient_search_uses_verified_cached_data(self):
        self.api("GET", "/cocktails/11003")
        self.api("GET", "/cocktails?ingredient=Gin")
        self.requests.clear()
        with patch.dict(os.environ, {"SIPWISE_CATALOG_OFFLINE": "1"}):
            self.assertEqual(self.api("GET", "/health")["catalog"], "cache_only")
            result = self.client.get(BASE + "/cocktails?ingredient=gin&alcoholic=true")
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.headers["X-SipWise-Search-Coverage"], "cached")
            self.assertIn("11003", [r["id"] for r in result.json()])
            self.api("GET", "/cocktails?ingredient=missing", 503)
            self.assertEqual(self.requests, [])

    def test_direct_filter_outage_keeps_its_recent_verified_list(self):
        first = self.api("GET", "/cocktails?ingredient=Gin")
        self.mock.side_effect = TimeoutError()
        result = self.client.get(BASE + "/cocktails?ingredient=GIN")
        self.assertEqual(result.headers["X-SipWise-Search-Coverage"], "cached")
        self.assertEqual({r["id"] for r in first}, {r["id"] for r in result.json()})
        with database.connect() as db:
            db.execute("UPDATE ingredient_discovery SET checked_at=checked_at-604801")
        self.api("GET", "/cocktails?ingredient=Gin", 503)

    def test_partial_ingredient_search_and_safe_provider_status(self):
        def send(url, timeout):
            if "search.php" in url:
                raise TimeoutError()
            return response({"drinks": [drink()]})

        self.mock.side_effect = send
        self.assertEqual(
            [r["id"] for r in self.api("GET", "/cocktails?ingredient=gin")], ["11003"]
        )
        self.assertEqual(self.api("GET", "/plans/provider"), {"configured": False})
        with patch.dict(
            os.environ,
            {
                "SIPWISE_LLM_BASE_URL": "https://example.test/v1",
                "SIPWISE_LLM_MODEL": "sample",
                "SIPWISE_LLM_API_KEY": "private",
            },
        ):
            self.assertEqual(self.api("GET", "/plans/provider"), {"configured": True})

    def test_random_endpoint_failure_uses_a_live_catalog_alternative(self):
        with patch.object(
            provider,
            "get_random_cocktail",
            side_effect=provider.UpstreamUnavailableError("timeout"),
        ) as random_request:
            recipe = self.api("GET", "/cocktails/random")
        self.assertEqual(recipe["alcohol_type"], "alcoholic")
        self.assertEqual(random_request.call_count, 1)
        self.assertTrue(any("filter.php?a=Alcoholic" in u for u in self.requests))

    def test_random_repeats_non_alcoholic_and_bounded_fallback(self):
        self.randoms = ["200", "300", "11003", "11007"]
        self.assertEqual(self.api("GET", "/cocktails/random")["id"], "11003")
        self.assertEqual(
            self.api("GET", "/cocktails/random?exclude=11003")["id"], "11007"
        )
        self.randoms = ["200"]
        self.requests.clear()
        self.assertEqual(
            self.api("GET", "/cocktails/random?exclude=11003")["id"], "11007"
        )
        self.assertEqual(sum("random.php" in u for u in self.requests), 3)
        self.api("PUT", "/favorites/11007", 204)

    def test_bounded_parallel_details_and_isolated_failure(self):
        gate = threading.Barrier(4, timeout=2)
        lock = threading.Lock()
        names, active, peak, started = set(), 0, 0, 0

        def delayed(url, timeout):
            nonlocal active, peak, started
            with lock:
                active += 1
                started += 1
                first = started <= 4
                peak = max(peak, active)
                names.add(threading.current_thread().name)
            try:
                if first:
                    gate.wait()
                time.sleep(0.02)
                key = parse_qs(urlparse(url).query)["i"][0]
                if key == "9":
                    return io.BytesIO(b"<html>")
                return response({"drinks": [drink(key)]})
            finally:
                with lock:
                    active -= 1

        with patch.object(provider, "urlopen", side_effect=delayed):
            result = self.api(
                "GET", "/cocktails/batch", params=[("ids", str(i)) for i in range(10)]
            )
        self.assertEqual(result["failed_ids"], ["9"])
        self.assertEqual(len(result["recipes"]), 9)
        self.assertEqual(peak, 4)
        self.assertEqual(len(names), 4)
        print(
            f"batch: peak={peak}, thread_count={len(names)}, completed=9, isolated_failure=1"
        )

    def test_favorites_and_manual_plans(self):
        for _ in range(2):
            self.api("PUT", "/favorites/11003", 204)
        self.assertEqual(len(self.api("GET", "/favorites")), 1)
        self.api("PUT", "/plans/days/2026-11-16", 422, json={"cocktail_id": "11003"})
        self.prefs(1)
        plan = self.api("PUT", "/plans/days/2026-11-16", json={"cocktail_id": "11003"})
        self.assertEqual(len(plan["items"]), 7)
        self.api("PUT", "/plans/days/2026-11-17", 422, json={"cocktail_id": "11007"})
        self.api("PUT", "/plans/days/2026-11-16", json={"cocktail_id": "11007"})
        self.api("PUT", "/plans/days/2026-11-23", json={"cocktail_id": "11003"})
        self.api("DELETE", "/favorites/11003", 204)
        self.assertEqual(self.api("GET", "/favorites"), [])
        self.api("PUT", "/plans/days/2026-11-16", json={"cocktail_id": None})
        self.assertEqual(
            self.api("GET", "/plans?week=2026-11-16")["items"][0]["type"], "no_drink"
        )
        self.assertEqual(
            self.api("GET", "/plans?week=2026-11-23")["items"][0]["cocktail_id"],
            "11003",
        )
        self.assertEqual(
            self.api("GET", "/stats/summary?month=2026-11")["log_count"], 0
        )

    def test_log_crud_estimates_tags_and_month_boundaries(self):
        data = {
            "cocktail_id": "11003",
            "servings": 1,
            "consumed_at": "2026-10-31T16:05:00Z",
            "rating": 4,
            "flavor_tags": [" Bitter ", "bitter", "herbal"],
            "notes": "Good",
        }
        log = self.api("POST", "/logs", 201, json=data)
        path = "/logs/" + str(log["id"])
        self.assertEqual(self.api("GET", "/logs?month=2026-10"), [])
        self.assertEqual(len(self.api("GET", "/logs?month=2026-11")), 1)
        updated = self.api(
            "PATCH", path, json={"servings": 2, "rating": None, "notes": None}
        )
        self.assertAlmostEqual(
            updated["estimated_kcal"], 2 * log["estimated_kcal"], delta=0.02
        )
        self.assertAlmostEqual(
            updated["estimated_alcohol_grams"],
            2 * log["estimated_alcohol_grams"],
            delta=0.02,
        )
        stats = self.api("GET", "/stats/summary?month=2026-11")
        self.assertEqual(stats["estimated_kcal_log_count"], 1)
        self.assertEqual(
            stats["flavors"],
            [{"tag": "bitter", "count": 1}, {"tag": "herbal", "count": 1}],
        )
        for bad in [
            {"rating": 6},
            {"servings": 0},
            {"servings": None},
            {"consumed_at": "2026-11-01T10:15"},
        ]:
            self.api("PATCH", path, 422, json=bad)
        self.api("DELETE", path, 204)
        self.api("DELETE", path, 404)
        self.assertIsNone(
            self.api("GET", "/stats/summary?month=2026-11")["estimated_kcal"]
        )
        self.api("GET", "/logs?month=2026-13", 422)

    def test_restart_backfills_cached_recipe_estimates_without_changing_log_details(self):
        cases = (
            ("12988", "Mulled Wine", (
                ("Water", "3 cups"), ("Sugar", "1 cup"), ("Cloves", "12"),
                ("Cinnamon", "2"), ("Lemon peel", "1"), ("Red wine", "750 ml"),
                ("Brandy", "1/4 cup"),
            ), (153.73, 8.97)),
            ("17204", "Long Island Iced Tea", (
                ("Vodka", "1/2 oz"), ("Tequila", "1/2 oz"), ("Light rum", "1/2 oz"),
                ("Gin", "1/2 oz"), ("Coca-Cola", "1 dash"), ("Lemon peel", "Twist of"),
            ), (129.58, 18.67)),
        )
        original = []
        fields = ("estimated_kcal", "estimated_alcohol_grams")
        for key, name, ingredients, expected in cases:
            raw = drink(key, name)
            for index, (ingredient, measure) in enumerate(ingredients, 1):
                raw[f"strIngredient{index}"] = ingredient
                raw[f"strMeasure{index}"] = measure
            self.rows[key] = raw
            database.cache_cocktail(provider.to_detail(raw))
            log = self.api("POST", "/logs", 201, json={
                "cocktail_id": key, "servings": 1,
                "consumed_at": "2026-11-18T10:09:00Z",
                "rating": 4, "flavor_tags": ["herbal"], "notes": "Keep this tasting",
            })
            self.assertEqual(tuple(log[field] for field in fields), expected)
            original.append({**log, "cocktail_name": name})

        with database.connect() as db:
            db.execute("UPDATE drink_logs SET estimated_kcal=NULL, estimated_alcohol_grams=NULL")

        request_count = len(self.requests)
        for _ in range(2):
            with TestClient(app) as restarted:
                logs = restarted.get(BASE + "/logs?month=2026-11").json()
                self.assertEqual(logs, list(reversed(original)))
                stats = restarted.get(BASE + "/stats/summary?month=2026-11").json()
                self.assertEqual(stats["estimated_kcal_log_count"], 2)
                self.assertEqual(stats["estimated_alcohol_log_count"], 2)
        self.assertEqual(len(self.requests), request_count)

    def test_independent_estimate_coverage(self):
        r = provider.to_detail(drink())
        r.ingredients[1].name = "Lime juice"
        r.ingredients[1].measure = None
        kcal, grams = estimates.estimates(r)
        self.assertIsNone(kcal)
        self.assertGreater(grams, 0)
        r.ingredients[0].measure = "splash"
        self.assertEqual(estimates.estimates(r), (None, None))
        self.assertAlmostEqual(estimates.volume("1 1/2 oz"), 44.3603, places=3)
        self.assertIsNone(estimates.volume("1/0 oz"))

    def test_fallback_validation_and_atomic_save(self):
        self.prefs(1)
        draft = self.draft()
        self.assertEqual(draft["status"], "fallback")
        self.assertEqual(draft["items"], [])
        self.assertIsNone(self.api("GET", "/plans?week=2026-11-16"))
        body = {
            "draft_id": draft["draft_id"],
            "week_start": str(WEEK),
            "items": self.items(),
        }
        original = self.api("POST", "/plans", json=body)
        for change in [
            {"cocktail_id": "999"},
            {"type": "alcohol_free"},
            {"type": "no_drink"},
            {"date": "2026-11-17"},
        ]:
            invalid = [dict(i) for i in body["items"]]
            invalid[0].update(change)
            self.api("POST", "/plans", 422, json={**body, "items": invalid})
        invalid = self.items()
        invalid[1].update(type="cocktail", cocktail_id="11007")
        self.api("POST", "/plans", 422, json={**body, "items": invalid})
        self.assertEqual(self.api("GET", "/plans?week=2026-11-16"), original)
        self.prefs(0)
        self.api("POST", "/plans", 422, json=body)
        self.api("POST", "/plans", 409, json={**body, "draft_id": "expired"})
        self.assertEqual(self.api("GET", "/logs?month=2026-11"), [])

    def test_llm_transport_success_and_invalid_responses(self):
        self.prefs(1)
        with patch.dict(
            os.environ,
            {
                "SIPWISE_LLM_MODEL": "test",
                "SIPWISE_LLM_BASE_URL": "http://example.test/v1",
            },
        ):
            for content, expected in [
                (json.dumps({"items": self.items()}), "draft"),
                ("not json", "fallback"),
                (json.dumps({"items": self.items("999")}), "fallback"),
                (json.dumps({"items": [self.items()[0]] * 7}), "fallback"),
            ]:
                model = {"choices": [{"message": {"content": content}}]}
                with patch.object(
                    planner, "urlopen", return_value=response(model)
                ) as call:
                    draft = self.draft()
                self.assertEqual(draft["status"], expected)
                request = call.call_args.args[0]
                self.assertTrue(request.full_url.endswith("/chat/completions"))
                self.assertIn(
                    "ranked_candidates",
                    json.loads(request.data)["messages"][1]["content"],
                )
                if expected == "draft":
                    self.api(
                        "POST",
                        "/plans",
                        json={k: draft[k] for k in ("week_start", "draft_id", "items")},
                    )

    def test_candidate_limits_and_offline_behavior(self):
        self.prefs(2, disliked_ingredients=["gIN"], max_kcal_per_drink=1)
        draft = self.draft()
        self.assertEqual([r["id"] for r in draft["candidates"]], ["200"])
        with patch.object(
            provider,
            "filter_by_alcohol",
            side_effect=provider.UpstreamUnavailableError(),
        ):
            offline = self.draft()
        self.assertEqual([r["id"] for r in offline["candidates"]], ["200"])
        self.assertIn("Some catalog", offline["message"])
        self.prefs(0, disliked_ingredients=["water"])
        none = self.draft()
        self.assertEqual(none["candidates"], [])
        self.assertEqual(none["status"], "fallback")

    def test_reopen_in_a_separate_process(self):
        writer = """
import io, json, os
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app
from app.services import cocktail_service as provider
def answer(url, timeout):
    return io.BytesIO(json.dumps({'drinks':[json.loads(os.environ['TEST_DRINK'])]}).encode())
with patch.object(provider, 'urlopen', side_effect=answer), TestClient(app) as client:
    assert client.put('/api/v1/preferences',json={'max_alcoholic_drink_days':2}).status_code == 200
    assert client.put('/api/v1/favorites/11003').status_code == 204
    assert client.put('/api/v1/plans/days/2026-11-16',json={'cocktail_id':'11003'}).status_code == 200
    assert client.post('/api/v1/logs',json={'cocktail_id':'11003','servings':1,
                       'consumed_at':'2026-11-16T12:00:00Z'}).status_code == 201
"""
        reader = """
from fastapi.testclient import TestClient
from app.main import app
with TestClient(app) as client:
    get = lambda p: client.get('/api/v1' + p).json()
    assert get('/favorites')[0]['id'] == '11003'
    assert get('/plans?week=2026-11-16')['items'][0]['cocktail_id'] == '11003'
    assert get('/logs?month=2026-11')[0]['servings'] == 1
    assert get('/preferences')['max_alcoholic_drink_days'] == 2
"""
        for code in (writer, reader):
            subprocess.run(
                [sys.executable, "-c", code],
                env={
                    **os.environ,
                    "SIPWISE_DB": str(self.path),
                    "TEST_DRINK": json.dumps(drink()),
                },
                cwd=Path(__file__).resolve().parents[1],
                check=True,
                capture_output=True,
                timeout=20,
            )

    def test_health_responds_while_recipe_request_is_waiting(self):
        from concurrent.futures import ThreadPoolExecutor

        entered, release = threading.Event(), threading.Event()

        def waiting(url, timeout):
            entered.set()
            if not release.wait(3):
                raise TimeoutError()
            return response({"drinks": [drink()]})

        with (
            patch.object(provider, "urlopen", side_effect=waiting),
            ThreadPoolExecutor(1) as client_pool,
        ):
            pending = client_pool.submit(self.api, "GET", "/cocktails/11003")
            try:
                self.assertTrue(entered.wait(2))
                self.assertEqual(self.api("GET", "/health")["status"], "ok")
                self.assertFalse(pending.done())
            finally:
                release.set()
            self.assertEqual(pending.result()["id"], "11003")

    def test_concurrent_day_writes_preserve_limit(self):
        from concurrent.futures import ThreadPoolExecutor

        self.prefs(1)
        self.api("GET", "/cocktails/11003")
        gate = threading.Barrier(2, timeout=2)

        def book(day):
            gate.wait()
            return self.client.put(
                BASE + "/plans/days/" + day, json={"cocktail_id": "11003"}
            ).status_code

        with ThreadPoolExecutor(2) as threads:
            self.assertEqual(
                sorted(threads.map(book, ["2026-11-16", "2026-11-17"])), [200, 422]
            )
        plan = self.api("GET", "/plans?week=2026-11-16")
        self.assertEqual(sum(i["type"] == "cocktail" for i in plan["items"]), 1)

    def test_background_on_detail_random_and_batch(self):
        self.rows["15300"] = drink("15300", "3-Mile Long Island Iced Tea")
        self.rows["16262"] = drink("16262", "H.D.")
        self.randoms = ["16262"]
        hd = self.api("GET", "/cocktails/random")
        self.assertIsNone(hd["story"])
        self.assertEqual(hd["background_note"]["kind"], "related")
        self.assertIn("flyingboatmuseum.com", hd["background_note"]["source_url"])
        self.assertEqual(hd, self.api("GET", "/cocktails/16262"))
        batch = self.api("GET", "/cocktails/batch", params=[("ids", "15300"), ("ids", "11007")])
        long_island, margarita = batch["recipes"]
        self.assertIsNone(long_island["story"])
        self.assertIn("1970s", long_island["background_note"]["summary"])
        self.assertTrue(margarita["story"]["source_url"].endswith("/margarita/"))
        self.assertIsNone(margarita["background_note"])

    def test_unlisted_recipe_only_uses_known_ingredients(self):
        row = self.rows["300"]
        row.update(strDrink="Gin Fizz", strIngredient1="  GrEnAdiNe  ",
                   strIngredient3=None, strIngredient4=None)
        detail = self.api("GET", "/cocktails/300")
        self.assertIsNone(detail["story"])
        self.assertEqual(detail["background_note"]["kind"], "ingredient")
        self.assertIn("pomegranate", detail["background_note"]["title"])
        water = self.api("GET", "/cocktails/200")
        self.assertEqual(water["background_note"]["kind"], "recipe")
        self.assertEqual(water["background_note"]["source_url"], water["recipe_source_url"])
        self.rows["301"] = {**row, "idDrink": "301", "strIngredient1": None}
        sparse = self.api("GET", "/cocktails/301")
        self.assertIsNone(sparse["story"])
        self.assertIsNone(sparse["background_note"])

    def test_editorial_update_on_cached_recipe_without_backend_restart(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(background, "DATA", Path(folder)):
            stories = Path(folder) / "cocktail_stories.json"
            stories.write_text("{}")
            (Path(folder) / "cocktail_context.json").write_text('{"related":{},"ingredients":[]}')
            self.assertIsNone(self.api("GET", "/cocktails/11003")["story"])
            old_mtime = stories.stat().st_mtime_ns
            story = dict(summary="New archival record.", source_title="Archive", source_url="https://example.test/archive")
            stories.write_text(json.dumps({"11003": story}))
            os.utime(stories, ns=(old_mtime, old_mtime + 2_000_000_000))
            refreshed = self.api("GET", "/cocktails/11003")
            self.assertEqual(refreshed["story"], story)
            self.assertIsNone(refreshed["background_note"])
            self.assertEqual(sum("lookup.php" in u for u in self.requests), 1)

    def test_unknown_calories_excluded_and_rating_changes_order(self):
        self.rows["11003"]["strIngredient3"] = "Unreferenced ingredient"
        self.prefs(2, max_kcal_per_drink=500)
        self.assertNotIn("11003", [r["id"] for r in self.draft()["candidates"]])
        self.prefs(2, preferred_flavors=["bitter"])
        self.api(
            "POST",
            "/logs",
            201,
            json={
                "cocktail_id": "11003",
                "consumed_at": "2026-11-16T19:00:00+08:00",
                "servings": 1,
                "rating": 5,
                "flavor_tags": ["bitter"],
            },
        )
        self.assertEqual(self.draft()["candidates"][0]["id"], "11003")

    def test_random_can_exhaust_alcoholic_catalog(self):
        self.randoms = ["200"]
        del self.rows["11003"], self.rows["11007"]
        self.api("GET", "/cocktails/random", 503)
        self.assertEqual(sum("random.php" in u for u in self.requests), 3)

    def test_starter_database_migration(self):
        path = self.path.with_name("old.sqlite3")
        with sqlite3.connect(path) as db:
            db.execute(
                "CREATE TABLE cocktails(id TEXT PRIMARY KEY,payload_json TEXT NOT NULL)"
            )
            db.execute("INSERT INTO cocktails VALUES('11003','{}')")
        with patch.object(database, "DATABASE_PATH", path):
            database.initialize()
            self.assertIsNone(database.get_cached_cocktail("11003"))
            self.api("GET", "/cocktails/11003")
            self.assertEqual(database.get_cached_cocktail("11003").name, "Negroni")
