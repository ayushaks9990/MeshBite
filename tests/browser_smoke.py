"""Optional end-to-end test against a running demo. No tile traffic or real charges."""

import os

from playwright.sync_api import sync_playwright

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page(viewport={"width": 390, "height": 844})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on(
        "response",
        lambda res: errors.append(f"{res.status} {res.url}") if res.status >= 400 else None,
    )
    page.route("https://tile.openstreetmap.org/**", lambda route: route.fulfill(status=204))
    page.goto(os.getenv("WEB_URL", "http://localhost:8080"))
    page.locator(".view").first.click(timeout=90000)
    page.get_by_text("Add +", exact=True).first.click()
    page.get_by_text("View cart", exact=False).click()
    page.get_by_text("Place order", exact=True).click()
    page.get_by_text("delivered", exact=False).first.wait_for(timeout=90000)
    assert not errors, errors
    browser.close()
