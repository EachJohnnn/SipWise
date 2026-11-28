# SipWise REST API

Base path `/api/v1`. JSON request and response bodies. All dates use ISO 8601. OpenAPI and its interactive explorer are available at `/openapi.json` and `/docs`.

## Catalog and favorites

| Method and path | Response |
|---|---|
| GET /health | 200. Database connectivity and catalog mode (live or cache_only). The health check reads SQLite. |
| GET /cocktails/search?name=Negroni | 200. Array of recipe summaries. Optional alcoholic=true or false restricts the known classification. |
| GET /cocktails?ingredient=Gin | 200. Single-ingredient results. Sparse lists are supplemented with verified ingredient-slot matches from bounded official name/letter searches. |
| GET /cocktails?alcoholic=false | 200. The upstream classification list. When combined with ingredient, known matching classifications and matching unclassified IDs in the classification list are retained. |
| GET /cocktails/random?exclude=11003 | 200. One alcoholic detail. Optional exclusion prevents repeating the last ID. After three random attempts the server checks up to three distinct IDs from the alcoholic list. |
| GET /cocktails/{id} | 200. Complete normalized recipe, cached by ID, with the current editorial story where available. |
| GET /cocktails/batch?ids=11003&ids=11007 | 200. Up to 12 IDs per request. Returns recipes and failed_ids, preserving order within each group. |
| GET /favorites | 200. Most recently saved summaries first. |
| PUT /favorites/{id}, DELETE /favorites/{id} | 204. Idempotent save or removal. Adding first resolves a real recipe. |

A summary contains `id, name, image_url, alcohol_type`. Alcohol classifications are `alcoholic, non_alcoholic, optional, unknown`. Details add `category, glass, ingredients, instructions, recipe_source_url, story, background_note`. Ingredient slots 1–15 preserve order, pairing `name` with its own nullable `measure`. Other optional fields may also be null. Drink-specific stories contain `summary, source_title, source_url`. If no drink-specific source is available, `story` is null and the API may supply a `background_note` with `kind, title, summary, source_title, source_url`. The kinds are `related` for a documented cocktail tradition, `ingredient` for an exact match in the ingredient list, and `recipe` for observations from the catalog record. An insufficient record can leave both fields null. Detail, batch and random responses use the same selection, including previously cached recipes.

Empty searches return an empty array. If the direct filter is unreachable, verified local details and search snapshots from the past seven days can be returned with X-SipWise-Search-Coverage: cached. If there are no local matches, the upstream error is preserved. A supplemental lookup is reused for one hour. On refresh failure, verified matches up to seven days old may be included. The X-SipWise-Search-Coverage header is partial when enrichment fails or workers are busy.

## Tasting journal and insights

| Method and path | Response |
|---|---|
| GET /logs?month=2026-11 | 200. Shanghai calendar month, descending timestamp and ID, with cocktail_name. |
| POST /logs | 201. Stored log, ID, estimated_kcal and estimated_alcohol_grams. |
| PATCH /logs/{id} | 200. Partial update. Recalculates estimates from the final recipe and servings. |
| DELETE /logs/{id} | 204. Removes the entry. |
| GET /stats/summary?month=2026-11 | 200. Monthly log count, estimated subtotals, coverage for each estimate and flavor frequencies. |

Example log request

```json
{"cocktail_id":"11003","consumed_at":"2026-11-16T19:30:00+08:00","servings":1,"rating":4,"flavor_tags":["bitter","herbal"],"notes":"Orange on the finish."}
```

Timestamps require an offset and are stored in UTC. Servings must be finite, greater than 0 and at most 1000. Rating is an integer from 1 to 5 or null. PATCH accepts null for removing a rating or notes, and an empty array for clearing tags. Tags are trimmed, case-folded and deduplicated. Missing reference values or unconvertible measures can make either estimate null independently.

Example monthly response

```json
{"month":"2026-11","log_count":2,"estimated_kcal":160,"estimated_kcal_log_count":1,"estimated_alcohol_grams":null,"estimated_alcohol_log_count":0,"flavors":[{"tag":"bitter","count":2}]}
```

## Preferences and weekly plans

| Method and path | Response |
|---|---|
| GET /preferences, PUT /preferences | 200. One local preference record. PUT replaces it, with defaults for omitted fields. |
| GET /plans/provider | 200. Returns only {"configured":true} or {"configured":false}. Tests presence of base URL and model ID. Generation tests actual connectivity. |
| GET /plans?week=2026-11-16 | 200. SavedPlan for the specified Monday, or null. |
| PUT /plans/days/2026-11-18 | 200. Supply {"cocktail_id":"11003"} to set or replace a drink, or {"cocktail_id":null} to clear it. Returns the full saved week. |
| POST /plans/generate | 200. Supply {"week_start":"2026-11-16"}. Returns an editable draft or ranked candidates. |
| POST /plans | 200. Submit draft_id, week_start and seven items. Validates and atomically replaces that week. |

Initial preferences

```json
{"preferred_flavors":[],"available_ingredients":[],"disliked_ingredients":[],"prefer_non_alcoholic":false,"max_alcoholic_drink_days":0,"max_kcal_per_drink":null}
```

Weekly limits range from 0 to 7. An optional positive calorie limit excludes unknown calorie estimates. Exclusions match whole ingredient names, case-insensitively. Pantry overlap, flavors, ratings and alcohol-free preference affect the order of eligible recipes.

PlanDraft contains `draft_id, week_start, status, candidates, items, message`. A validated model response has status `draft` and seven items. Status `fallback` contains an empty items array and the available ranked candidates for manual assignment. A week with no eligible candidates can have seven unscheduled dates. Each item includes date, type, cocktail_id and optional reason. Allowed types are `cocktail, alcohol_free, no_drink`. The first two require a matching recipe classification. An unscheduled date requires a null ID. SavedPlan adds the nullable cocktail_name to each date. The server revalidates the shortlist, current and original preferences, dates, IDs and types before saving. A plan edit leaves tasting logs independent.

## Errors

```json
{"error":{"code":"NOT_FOUND","message":"Cocktail not found"}}
```

| HTTP | Code | Meaning |
|---|---|---|
| 404 | NOT_FOUND | Unknown recipe, log or resource |
| 409 | DRAFT_EXPIRED | Expired, evicted or lost draft after restart |
| 422 | VALIDATION_ERROR | Invalid field, week, date, classification, ID or preference constraint |
| 502 | UPSTREAM_INVALID_RESPONSE | Invalid provider JSON, fields or lookup ID |
| 503 | UPSTREAM_UNAVAILABLE | Unreachable provider, timeout, exhausted worker capacity or no suitable random recipe |

See the [official upstream V1 reference](https://www.thecocktaildb.com/api.php).
