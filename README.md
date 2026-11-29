# SipWise

SipWise is a single-user cocktail journal. Search by an ingredient in your cabinet, open a complete recipe, save favorites, schedule drinks and record what you actually tasted. Insights summarize journal entries, flavor tags and available estimates. The app uses Vue 3, Axios, ECharts, FastAPI, SQLite and the official TheCocktailDB V1 JSON API.

## Project Team Info

Haohan Shen (Jay) and Yichi Zhang · **Project 3 · Global Recipe & [TheCocktailDB](https://www.thecocktaildb.com/api.php) · SipWise** · [Git repository](https://github.com/EachJohnnn/SipWise)

## Description

A home user can look up a recipe, read its sourced background and record a tasting. A stable catalog ID connects the recipe to favorites, journal entries and planned drinks across sessions.

The weekly planner filters real recipes against the user's preferences before requesting a model draft. Users review the week before saving it. Only confirmed tastings count toward the monthly intake estimates.

## Features

- Search by name or ingredient, filter by alcohol type and discover a random alcoholic recipe.
- Read measures, instructions and attributed background notes; keep favorites across sessions.
- Log servings, ratings and flavor tags; inspect monthly totals and estimate coverage.
- Review, edit and save a seven-day plan, with rule-ranked suggestions when model generation fails.

## Setup

### Run on a Mac

Open `SipWise.code-workspace` in VS Code. On a configured Mac, each new integrated zsh terminal activates the named `sipwise` environment. The workspace uses Conda's zsh initialization and its `default_activation_env` setting (tested with Conda 26.5.3). Python and Node share the project-local prefix `.conda/envs/sipwise`.

On a fresh checkout, run the following once from the project root in a Conda-initialized terminal.

```bash
export CONDA_ENVS_PATH="$PWD/.conda/envs"
conda create -y --prefix "$CONDA_ENVS_PATH/sipwise" -c conda-forge python=3.12 nodejs=22 pip
conda activate sipwise
python -m pip install -r backend/requirements-test.txt
(cd frontend && npm ci && npm run build)
```

From the activated workspace terminal, start the application with:

```bash
(cd backend && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000)
```

In an ordinary terminal you can activate by absolute path, or run `export CONDA_ENVS_PATH="$PWD/.conda/envs"` from the project root and then `conda activate sipwise`. In Finder, open `SipWise.code-workspace` with VS Code, or use `code SipWise.code-workspace` in a terminal. Open a fresh integrated terminal if one was already running before setup. Rebuild after frontend changes. Stop the server with Ctrl+C. [Application](http://127.0.0.1:8000/) · [Interactive API](http://127.0.0.1:8000/docs)

For frontend development, run FastAPI on port 8000 and `npm run dev` in a second terminal in `frontend/`. Open [Vite on port 5173](http://127.0.0.1:5173/). It proxies requests under `/api` to FastAPI on port 8000. Set `SIPWISE_BACKEND_URL` when launching Vite to select another backend. An existing Python 3.12 virtual environment and Node 22.12+ (22.x) or 24.x can also run these commands.

## Configure the weekly planner

**Save preferences** calls the local API and persists settings in SQLite. The default weekly allowance is **zero days with alcohol**. Increase it in **Planner → Planning preferences** and save before scheduling alcoholic drinks. Each date has one drink slot. Saving a new selection replaces that date’s drink.

**Generate weekly draft** is the action that contacts the optional model. Copy the example once and enter the settings for your own OpenAI-compatible service.

```bash
test -f backend/.env || cp backend/.env.example backend/.env
```

| Setting in backend/.env | Value |
|---|---|
| COCKTAILDB_KEY | Defaults to educational key 1 |
| SIPWISE_CATALOG_OFFLINE | Set to 1 for a session with no upstream network access. Ingredient search can use verified local records, and opened recipes retain their cached details. |
| SIPWISE_DB | Optional absolute SQLite path. Default is backend/var/sipwise.sqlite3 |
| SIPWISE_LLM_BASE_URL | Provider base including the API version, for example http://127.0.0.1:18080/v1 for a tunnel listening there |
| SIPWISE_LLM_MODEL | Exact model ID accepted by that provider |
| SIPWISE_LLM_API_KEY | Bearer token for providers that require one |

FastAPI reads this file at startup. Exported process settings take precedence. Restart FastAPI after editing. **Planner → Plan suggestions** displays whether the model settings are present. A successful generation displays **AI draft**. A missing configuration, unreachable service or rejected draft yields ranked candidates with an explanation. A draft requires eligible recipes. The server appends `/chat/completions` to the base and keeps credentials server-side.

## Discover and record

- For ingredient searches the app queries the live free filter. When fewer than six unique results come back, it can check full recipes from name and first-letter searches. It matches actual ingredient slots and deduplicates by drink ID. Whisky and whiskey also match common named whiskey styles. A verified supplemental query is reused for one hour. If a refresh fails, recent cached matches can be included and a partial-results notice offers a retry. The result count covers the requests made and can vary.
- Open a card for measures, instructions, classification, glassware and source. Under **Behind the drink**, After Dinner Cocktail compares a 1930 printed recipe with the current version. Other entries include Margarita, Negroni and Gin Basil Smash. For 3-Mile Long Island Iced Tea and H.D., the page identifies the related tradition and links its source. Recipes without a documented history can show ingredient history or a note based on the catalog record. These notes work for cached details and require no API key. The photo on the cover is the Negroni image credited to TheCocktailDB on drink 11003. [Recipe and image source](https://www.thecocktaildb.com/drink/11003)
- **Surprise me** retrieves an alcoholic recipe. **Favorites** keeps saved recipes. **Planner** stores confirmed schedules across weeks. **Journal** records actual consumption, using Shanghai local dates. **Insights** reports journal counts, flavor frequencies and partial estimates with their coverage.
- Classroom walkthrough: find Negroni, open its recipe and story, save it, log a tasting, check Insights, set the weekly limit, then schedule the drink. Generate, edit and confirm an entire week. Reopen the app to check the saved plan.

## File Overview

The responsibility column follows the team development plan. Both members should confirm their final assignments before submission.

| Files | Responsibility | Purpose |
|---|---|---|
| `backend/app/main.py`, `database.py`, `schemas.py`, `local_schemas.py`, `data/local_schema.sql` | Haohan, foundation | Start the API, validate requests and persist local data. |
| `backend/app/routers/cocktails.py`, `services/{catalog,cocktail_service,background}.py` | Haohan | Search and normalize upstream recipes, cache details and attach stories. |
| `backend/app/data/cocktail_{stories,context}.json` | Yichi, editorial review | Attribute background material and distinguish its relationship to a recipe. |
| `backend/app/routers/personal.py`, `services/journal.py` | Yichi (journal), Haohan (statistics and planning endpoints) | Record actual tastings and expose personal data operations. |
| `backend/app/services/{estimates,planner}.py`, `data/ingredient_reference.json` | Haohan | Compute estimates, rank candidates and validate weekly plans. |
| `frontend/src/`, `frontend/index.html`, `frontend/vite.config.js` | Yichi, interface workstream | AI-generated interface and build setup for the user workflows. |
| `backend/tests/`, `frontend/tests/`, `scripts/package_source.py` | Haohan (API regression), Yichi (workflow acceptance and delivery) | Exercise the API, browser flow and packaging. |
| `tools/ui-ux-pro-max/` | Third-party upstream | Vendored design tooling and its license. |

## AI Acknowledgement

We used Codex and the [UI/UX Pro Max skill](tools/ui-ux-pro-max/SKILL.md) as design aids for the Vue frontend and used AI to help organize and lay out our presentation slides. AI generated the frontend implementation and helped produce the initial project scaffold. It also assisted with the README and backend comments, docstrings and type annotations. Codex helped implement the Insights estimate update, the SQLite backfill and the accompanying regression test. Frontend source files carry file-wide AI provenance comments. The optional model inside SipWise generates draft schedules for users to review.

### Yichi Zhang

I used AI-assisted frontend design and slide preparation to work through how to present the same workflow in the app and in the defense. My focus was on tracing a tasting from recipe discovery through the Journal to Insights, including how loading and error states affect what a user sees. The Insights example helped me connect the displayed totals and coverage counts to the underlying journal records and their available estimates.

### Haohan Shen (Jay)

I used AI assistance with the initial application scaffold and backend explanations while working on the API and data layer. My focus was on tracing how an upstream recipe becomes a validated response and a cached SQLite record, and how the tests exercise that flow. The planner was another example for understanding how to constrain model output by validating recipe IDs and dates before saving a weekly plan.

## Estimates and local data

- [Mulled Wine (12988)](https://www.thecocktaildb.com/drink/12988) lists about 1.5 L of measured liquid. SipWise assumes ten approximately 150 mL pours, counts the dissolved sugar and excludes whole cloves, cinnamon sticks and peel from intake. Estimates use the recipe before heating, with no adjustment for evaporation, alcohol loss or dissolved sugar volume.
- [Long Island Iced Tea (17204)](https://www.thecocktaildb.com/drink/17204) uses the four spirits in this catalog entry, with 1/8 US teaspoon as the estimate for the coloring dash of cola and the lemon twist treated as garnish. The ingredient reference file cites USDA, NIAAA, MedlinePlus and Coca-Cola. Actual pours and brands can differ.
- On startup, SipWise fills missing journal estimates from locally cached recipes in one SQLite transaction. Existing estimates and personal fields are preserved. Entries with insufficient local information may still show Unknown.

Git ignores the local SQLite file. To update the same checkout, stop SipWise, back up the active database, run `git pull --ff-only`, then restart. For the default path, run this from the repository root and use a fresh backup filename. For a custom database, substitute the active `SIPWISE_DB` path.

```bash
sqlite3 backend/var/sipwise.sqlite3 ".backup 'backend/var/sipwise-before-update.sqlite3'"
sqlite3 -readonly backend/var/sipwise-before-update.sqlite3 'PRAGMA integrity_check;'
```

Keep using the same database path. If moving to a new checkout, point `SIPWISE_DB` at the existing file or a verified SQLite backup. To restore the backup, stop the app and use SQLite's `.restore` command against the active database. A Git pull requires no SQLite merge.

## Verify and package

Run these commands with the project environment active. The tests create separate temporary databases.

```bash
(cd backend && python -m unittest discover -s tests -v)
(cd frontend && npm test && npm run build)
(cd backend && python tests/live_demo.py)
python scripts/package_source.py
```

Set `SIPWISE_REQUIRE_LLM=1` when running the live demo to require a validated response from a configured model. For browser acceptance, build the frontend first, then run the following.

```bash
python -m pip install playwright
python -m playwright install chromium
(cd backend && python tests/browser_demo.py)
```

A dedicated Chromium test page exposed over CDP can also run the browser checks with Playwright 1.65+. Set `SIPWISE_BROWSER_CDP_URL` to that test browser’s loopback debugging URL. The script navigates its first page.

The source archive is written to `dist/SipWise-source.zip`. It contains application sources, tests, documentation, the cover photo and project-local design tooling. Runtime dependencies, personal data and credentials stay on the developer machine. [Course acceptance and team assignments](docs/development-plan.md) · [REST API](docs/api-contract.md) · [TheCocktailDB documentation](https://www.thecocktaildb.com/api.php)
