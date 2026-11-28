# SipWise development and acceptance

SipWise is the Cocktail Variation of the Global Recipe & Meal Data coursework. Haohan owns workstream A and Yichi owns workstream B. Each has 23 points. Use dependency order until the course publishes a submission date. [Team repository](https://github.com/EachJohnnn/SipWise) · [Research proposal](https://chatgpt.com/library?file_id=libfile_03a6f707b63881918d50c0e2f8f9fdd7&account_id=personal)

## Scope and architecture

The local, single-user app offers recipe discovery, editorial stories, favorites, weekly planning, a tasting journal and insights. Each collaborator runs a separate SQLite database. Login, per-user isolation and cross-device synchronization are outside the MVP.

| Component | Responsibility |
|---|---|
| Vue 3, Axios and ECharts | Discover, recipe and random views, favorites, seven-day planner, journal, insights. Navigation, request states, asynchronous image decoding and chart rendering. Vite proxies the development API. FastAPI serves the production build. |
| FastAPI | Routers validate inputs. Catalog services call TheCocktailDB, normalize recipes and attach sourced stories. Personal services implement favorites, logs, estimates, stats, preferences and plans. Pydantic types define the wire contract. |
| SQLite | Persists recipe cache, favorites, tasting entries, preferences and confirmed schedules. Database operations use foreign keys and write transactions. |
| Optional model | Server-side OpenAI-compatible chat completions. Real candidate IDs and dates constrain a seven-day plan. Failed generation returns rule-ranked candidates for manual scheduling. |
| Design tooling | Project-local UI/UX Pro Max scripts, reference data and MIT license in tools/ui-ux-pro-max. AGENTS.md records the upstream revision and runnable commands. Tooling runs during design. The application runs independently. |

### Data model

| Table | Keys, fields and rules |
|---|---|
| cocktails | Stable upstream text ID is the primary key. payload_json stores normalized recipe details. is_live marks recipes retrieved from the real catalog. Old fixture records remain misses until refreshed. |
| ingredient_discovery | Bounded cache of up to 192 supplemental results, keyed by ingredient, search field and query. A result is fresh for one hour. An unsuccessful refresh can reuse verified entries up to seven days old and sets a partial-results header. |
| favorites | cocktail_id is both primary key and foreign key. An existing favorite can be added again safely. created_at orders the saved collection. |
| drink_logs | ID, cocktail_id, consumed_at in UTC, positive servings, optional 1–5 rating, tags, notes and separate estimated energy/alcohol fields. Shanghai local time determines calendar months. |
| user_preferences | One row holds preferred flavors, pantry, exclusions, alcohol-free preference, maximum weekly alcoholic days and optional kcal cap. |
| weekly_plan_items | One slot per date, Monday week_start, type, nullable cocktail_id and reason. Actual drinks reference recipes. An unscheduled date has a null ID. Weeks persist independently. |

The schema and migration are in `backend/app/database.py` and `backend/app/data/local_schema.sql`. Project directories follow their runtime roles: routes and validators in `backend/app`, business logic in `services`, editorial/reference data in `data`, API wrappers, components and views in `frontend/src`, tests in both projects. [REST contract and examples](api-contract.md)

### Catalog, concurrency and editorial policy

1. A single ingredient triggers the free filter request. Fewer than six distinct IDs permit supplemental name and one initial-letter lookup, with a second spelling for whisky/whiskey. Supplemental recipes must contain an exact normalized ingredient or a recognized whiskey style. Results are merged by ID. Short lists, skipped enrichment under load and catalog limits can all affect coverage. Multi-ingredient Premium search is outside this version.
2. Detail lookup opens all 15 slots with measures paired by index. Missing measures and origin information remain unknown. The production catalog path never serves the development fixture as a successful upstream response. Random tries three draws, then up to three verified alcoholic candidates from the free classification list. It can exclude the previous ID.
3. FastAPI dispatches synchronous route work off the event loop. Shared recipe workers use a four-thread pool, two admitted batches and four upstream HTTP slots. Detail batches accept up to 12 IDs and isolate an individual failure. Upstream calls have a five-second socket timeout, one retry for transient errors and a queue limit. Vue cancels obsolete searches; recipe images load lazily and decode asynchronously. The editorial cover is loaded eagerly and bundled locally.
4. Behind the drink first checks `cocktail_stories.json` by stable recipe ID for a drink-specific published account. Examples include After Dinner Cocktail (11010), Margarita (11007) and Negroni (11003). `cocktail_context.json` contains separately labeled related traditions and ingredient histories. Ingredient selection uses exact normalized ingredient names in editorial priority order. A recipe note may use the catalog record when neither source applies. These alternatives preserve unknown origins. The service reads the current editorial edition even on a SQLite cache hit. Each entry links to its source. Model explanations belong to the planner. [Negroni recipe](https://www.thecocktaildb.com/drink/11003) · [Negroni history](https://www.liquor.com/recipes/negroni/) · [V1 fields](https://www.thecocktaildb.com/AGENTS.md#understanding-drink-records)
5. The editorial interface uses burgundy, warm paper, amber, serif display headings, genuine cocktail photography and responsive search, weekly schedule and journal layouts. Inputs have labels, keyboard focus is visible and reduced-motion preferences disable image enlargement.

### Planning and estimates

- The planner reads up to 100 recent live cached recipes, recent ratings and flavor tags, then supplements from classification lists and the first available pantry ingredient, fetching at most 12 new details. It ranks at most 16 eligible candidates. Exclusions, per-drink calorie cap and zero alcoholic-day constraints filter before ranking.
- OpenAI-compatible generation uses a 15-second timeout and requests short English reasons. A draft must cover seven distinct dates with supported types, IDs and weekly totals. The single FastAPI process retains up to 128 draft snapshots for 30 minutes. The UI permits substitutions. The save transaction verifies both original and current preferences before replacing a week. A manual day edit replaces only that slot. A restart preserves confirmed plans; pending drafts expire.
- A journal entry represents consumption. Estimates use cited ingredient reference values, parsed volumes and servings. Units include ml, cl, dl, liters, US fl oz, teaspoons and tablespoons, with fractions and decimals. Unknown values propagate separately for kcal and grams of alcohol. Aggregates count coverage alongside known subtotals. A plan edit never creates a journal entry.
- Configure the model in backend/.env. The process environment has priority. GET /plans/provider exposes presence of settings, and actual generation reports a validated model draft or a fallback explanation. [Setup and environment variables](../README.md)

## Team milestones and issues

| Milestone | Exit criteria |
|---|---|
| M0 · Requirements and design | Agree on wire examples, IDs, provenance, time handling, missing values, plan states and ownership. |
| M1 · Foundation, recipes and stories | Both collaborators can start the app, find Negroni and open a recipe with and without a sourced story. |
| M2 · Journal and insights | Entries survive restart. Edits and deletions change monthly statistics. Unknown estimates have visible coverage. |
| M3 · Weekly plans | Generate, edit and reopen a week. Reject invalid IDs or limits. Confirm planning alone leaves consumption totals unchanged. |
| M4 · Validation and delivery | Each collaborator reproduces the demo on a clean checkout, reviews failure states and agrees on a submission tag. |

| Issue | Milestone | Owner / points | Dependencies | Deliverable and acceptance |
|---|---|---|---|---|
| D01 | M0 | A / 3 | — | Repository setup, data model, service config, route drafts and ignored runtime files. |
| D02 | M0 | B / 3 | Coordinate with D01 | Page flows, examples, story placement and acceptance cases approved together. |
| D03 | M1 | A / 5 | D01–02 | Live catalog, normalization, detail cache, discovery and random routes. Empty and upstream failure have separate outcomes. |
| D04 | M1 | B / 5 | D01–03 | Discover, filters, complete recipe and surprise view, with loading, empty and error states. |
| D05 | M1 | A / 2 | D03 | Join editorial stories by upstream ID. Return null when no source is available. |
| D06 | M1 | B / 2 | D02, D05 | Verify and display drink-specific stories, related traditions and ingredient notes with distinct labels and source links. |
| D07 | M2 | B / 5 | D01–03 | Journal CRUD and Vue calendar with rating, serving and ID validation. Split data routes and calendar UI into reviewable PRs. |
| D08 | M2 | A / 3 | D03, align with D07 | Cited ingredient reference table, scalable estimates, explicit unknowns. |
| D09 | M2 | A / 2 | D07–08 | Flavor frequencies and monthly intake subtotals with per-metric coverage. |
| D10 | M3 | A / 3 | D03, D09 | Persist preferences, rank real IDs, call the model, validate its draft and recover from upstream failure. |
| D11 | M3 | A / 2 | D10 | Save an entire validated week atomically, reopen it and update the same week. |
| D12 | M3 | B / 3 | D10–11 | Planner, preferences, model status, generation, manual edits, confirmation and fallback UI. |
| D13 | M3 | B / 2 | D10–12 | Regression cases for unknown IDs, duplicate dates, weekly limit and no journal side effects. |
| D14 | M4 | A / 3 | M1–3 | API regression tests, configuration and reproducible startup documentation. |
| D15 | M4 | B / 3 | M1–3 | Live demo, browser checks, source archive and team release sign-off. |

Create issues with an assignee, milestone, dependencies and acceptance criteria. Start from an up-to-date main branch in a clean working tree, create a feature branch and commit the relevant files. Push the branch and open a PR with the issue number, change summary, reproduction steps and actual test results. The other collaborator reviews and reruns the feature. Resolve conflicts on the feature branch and rerun the affected tests before merging. If permissions allow, require one approval on main. Track exit criteria at each milestone. Commit only source, examples and tests. Credentials and personal SQLite data belong on the local machine.

## Course acceptance record

Checks run on November 19, 2026. Controlled regression tests replace external responses, exercise the real FastAPI routes and use temporary SQLite databases. The separate live demo contacts TheCocktailDB.

| Coursework requirement | Implementation | Evidence |
|---|---|---|
| Complete recipe and origin | Recipe.vue, services/background.py, cocktail_stories.json and cocktail_context.json | Live detail with ingredients, instructions, image URL and sourced Negroni story. Regression cases cover sparse records, drink-specific stories, related traditions, ingredient matching, reading updated stories on cached details and consistent random/batch/detail responses. |
| Interactive ingredient search | Discover, search controller, catalog.ingredient_search | Direct upstream Gin and Whisky filters each returned one. Live SipWise returned 21 Gin and 3 Whisky recipes in this run. Tests cover false title matches, deduplication, aliases, encoding, partial failure, empty results and API errors. |
| Random alcoholic cocktail | Random route with exclusion and bounded fallback | Live demo retrieved two different alcoholic recipes. Regression cases cover non-alcoholic and optional-alcohol results and exhausted choices. |
| Persistent favorites | Favorites, Recipe and SQLite favorites | Live favorite PUT and GET. Regression tests cover repeat saves, removal and reopening the database in a fresh Python process. |
| Seven-day planner | Planner, daily update and whole-week transaction | Live demo saved and reopened seven days. Regression tests verify replacement, removal, different weeks, restart, simultaneous writes and rejection of invalid plans. |
| Real asynchronous loading and concurrency | Thread pool, HTTP semaphore, cancelable Vue queries and independent images | Instrumented test reported four worker threads, peak four active lookups, nine successes and one isolated failure. Health stayed responsive while a lookup was pending. JS tests exercise navigation while waiting and stale responses. |

The backend suite includes a cross-process JS/Python contract check. The frontend suite exercises the search state machine and Shanghai calendar behavior. The live demo also checked tasting logs, stats, preferences, real catalog candidates and rule-based planning. Regression tests exercise a controlled successful chat-completions response, malformed output and unapproved IDs. A production model call requires a configured provider. Reviewer approval, two independent clean-clone demonstrations and a release tag are team sign-off steps.

### Executed checks

| Check | Observed result |
|---|---|
| Behind the drink | On the local Vite site, Chromium opened the first Gin and Whisky matches from Discover, then checked the remaining cached recipes. All 11 pages displayed the expected English text, attribution label and source link. These records covered one drink-specific history, four related traditions and six ingredient histories. The backend suite passed 27 tests, the frontend suite passed 10 tests and the production build succeeded. Browser checks used cached real recipes. |
| Backend, frontend and production build | 23 Python tests and 9 Node tests passed, including a JS/Python contract and subprocess persistence. Vite built the production bundles. Ruff passed. Runtime versions were Python 3.12.15 and Node 22.23.5. |
| Interactive browser | Playwright drove a dedicated local Chromium engine through the built app and a temporary database. Passed ingredient/name search, detail, favorite, journal, insights, planner reload and removal, random exclusion, and injected empty/error/loading states. Navigation worked during an outstanding request. |
| Responsive layout | Browser measurements found no horizontal overflow on Discover, recipe, favorites, journal, planner and insights at 375, 768, 1024 and 1440 pixels. The review also exercised Show more, a real Whisky search, chart rendering, rule-generated candidates and weekly confirmation. |
| Fresh source archive and model transport | Both suites passed from an extracted copy. With a separate backend/.env and a controlled OpenAI-compatible HTTP server on loopback, the live demo retrieved actual cocktail data, sent the configured model ID and bearer header, accepted a seven-day draft, saved it and read it back. The user's real provider remains unconfigured. |
| External failure recovery | An earlier live run encountered HTTP 503 on random discovery. The random path now tries the independent alcoholic list after a failed random endpoint. A regression test covers that case and the subsequent live demo returned two different alcoholic recipes. |
| Design and language | All 49 bundled upstream design files matched their Git blob hashes. The design-system and Vue queries executed. A source scan found no Han characters in the app, tests, README or project documentation. The original vendor dataset retains its upstream examples. |
