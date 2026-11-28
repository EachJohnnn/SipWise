"""Live browser acceptance against the built Vue app and an isolated SQLite database."""

import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]


def exercise(url):
    with sync_playwright() as pw:
        cdp = os.getenv("SIPWISE_BROWSER_CDP_URL")
        if cdp:
            # An explicitly supplied, dedicated Chromium test page can be reused.
            browser = pw.chromium.connect_over_cdp(cdp, no_defaults=True)
            page = browser.contexts[0].pages[0]
        else:
            browser = pw.chromium.launch()
            page = browser.new_page()
        page.set_viewport_size({"width": 1050, "height": 800})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        expect.set_options(timeout=30_000)
        page.goto(url, wait_until="domcontentloaded")
        nav = page.get_by_role("navigation")
        cards = page.locator(".card")
        expect(cards.first).to_be_visible()
        expect(page.get_by_role("heading", name="Gin", exact=True)).to_be_visible()
        expect(cards.nth(1)).to_be_visible()
        page.get_by_role("button", name="Whisky", exact=True).click()
        expect(page.get_by_role("heading", name="Whisky", exact=True)).to_be_visible()
        expect(cards.nth(1)).to_be_visible()
        page.get_by_role("button", name="Gin", exact=True).click()
        expect(page.get_by_role("heading", name="Gin", exact=True)).to_be_visible()
        cards.first.click()
        expect(page.get_by_role("heading", name="Ingredients & measures")).to_be_visible()
        expect(page.locator(".ingredients")).to_contain_text("Gin", ignore_case=True)
        background = page.get_by_role("region", name="Behind the drink")
        expect(background.get_by_role("link")).to_be_visible()
        nav.get_by_text("Discover").click()
        page.get_by_role("button", name="Name").click()
        page.get_by_label("Cocktail name").fill("Negroni")
        page.get_by_role("button", name="Search recipes").click()
        cards.filter(has=page.get_by_text("Negroni", exact=True)).first.click()
        expect(page.get_by_text("Liquor.com · Negroni", exact=False)).to_be_visible()
        expect(background.get_by_text("Cocktail history", exact=True)).to_be_visible()
        page.get_by_role("button", name="Save to favorites").click()
        expect(page.get_by_role("button", name="Remove from favorites")).to_be_visible()
        page.get_by_role("link", name="Log this drink").click()
        page.get_by_label("Flavor tags").fill("bitter, herbal")
        page.get_by_role("button", name="Save entry").click()
        expect(page.get_by_text("Journal entry saved.")).to_be_visible()
        nav.get_by_text("Insights").click()
        expect(page.locator(".metrics strong").first).to_have_text("1")
        nav.get_by_text("Favorites").click()
        page.get_by_role("link", name="Schedule").first.click()
        page.get_by_label("Maximum days with alcohol per week").fill("2")
        page.get_by_role("button", name="Save preferences").click()
        expect(page.get_by_text("Preferences saved.")).to_be_visible()
        page.get_by_role("button", name="Save day").click()
        week = page.locator("ul.week-list")
        expect(week.get_by_role("link", name="Negroni", exact=True)).to_be_visible()
        page.reload()
        expect(week.locator("li")).to_have_count(7)
        expect(week.get_by_role("link", name="Negroni", exact=True)).to_be_visible()
        week.get_by_role("button").click()
        expect(week.get_by_role("link")).to_have_count(0)
        nav.get_by_text("Discover").click()
        page.get_by_role("link", name="Surprise me").click()
        expect(page.locator(".detail-body > .kicker")).to_contain_text("Alcoholic")
        previous = page.locator("article h1").inner_text()
        page.get_by_role("button", name="Surprise me again").click()
        expect(page.locator("article h1")).not_to_have_text(previous)
        # Inject empty and failed upstream responses only for failure-state UI tests.
        page.route(
            "**/api/v1/cocktails?ingredient=*", lambda route: route.fulfill(json=[])
        )
        nav.get_by_text("Discover").click()
        expect(page.get_by_text("No matching recipes.", exact=False)).to_be_visible()
        page.unroute("**/api/v1/cocktails?ingredient=*")
        page.route(
            "**/api/v1/cocktails?ingredient=*",
            lambda route: route.fulfill(
                status=503,
                json={
                    "error": {
                        "code": "UPSTREAM_UNAVAILABLE",
                        "message": "Catalog temporarily unavailable",
                    }
                },
            ),
        )
        page.get_by_role("button", name="Search recipes").click()
        expect(page.get_by_role("alert")).to_contain_text("Catalog temporarily unavailable")
        # Hold the next request open and navigate while the loading state is visible.
        page.unroute("**/api/v1/cocktails?ingredient=*")
        pending = []
        page.route(
            "**/api/v1/cocktails?ingredient=*", lambda route: pending.append(route)
        )
        page.get_by_role("button", name="Search recipes").click()
        expect(page.get_by_role("status").first).to_contain_text("Searching")
        nav.get_by_text("Favorites").click()
        expect(page.get_by_role("heading", name="Favorites")).to_be_visible()
        for route in pending:
            route.fulfill(json=[])
        page.set_viewport_size({"width": 375, "height": 812})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
        if not cdp:
            browser.close()


def main():
    if not (ROOT / "frontend/dist/index.html").exists():
        raise SystemExit("Build frontend first with npm ci and npm run build.")
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        url = f"http://127.0.0.1:{port}"
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
            cwd=ROOT / "backend",
            env={**os.environ, "SIPWISE_DB": str(Path(folder) / "test.sqlite3")},
        )
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    raise RuntimeError("Backend did not start")
                try:
                    with urlopen(url + "/api/v1/health", timeout=1):
                        break
                except OSError:
                    time.sleep(0.1)
            exercise(url)
            print("Live browser acceptance passed")
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    main()
