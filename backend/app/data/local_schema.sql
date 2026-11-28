CREATE TABLE IF NOT EXISTS favorites (
    cocktail_id TEXT PRIMARY KEY REFERENCES cocktails(id),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS drink_logs (
    id INTEGER PRIMARY KEY,
    cocktail_id TEXT NOT NULL REFERENCES cocktails(id),
    consumed_at TEXT NOT NULL,
    servings REAL NOT NULL CHECK(servings > 0),
    rating INTEGER CHECK(rating BETWEEN 1 AND 5),
    flavor_tags TEXT NOT NULL,
    notes TEXT,
    estimated_kcal REAL,
    estimated_alcohol_grams REAL
);
CREATE INDEX IF NOT EXISTS logs_time ON drink_logs(consumed_at);
CREATE TABLE IF NOT EXISTS user_preferences (
    id INTEGER PRIMARY KEY CHECK(id = 1), payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS weekly_plan_items (
    date TEXT PRIMARY KEY, week_start TEXT NOT NULL,
    type TEXT NOT NULL CHECK(type IN ('cocktail','alcohol_free','no_drink')),
    cocktail_id TEXT REFERENCES cocktails(id), reason TEXT,
    CHECK((type = 'no_drink') = (cocktail_id IS NULL))
);
CREATE INDEX IF NOT EXISTS plan_week ON weekly_plan_items(week_start);
CREATE TABLE IF NOT EXISTS ingredient_discovery (
    term TEXT NOT NULL, field TEXT NOT NULL, query TEXT NOT NULL,
    checked_at INTEGER NOT NULL, summaries TEXT NOT NULL,
    PRIMARY KEY (term, field, query)
);
