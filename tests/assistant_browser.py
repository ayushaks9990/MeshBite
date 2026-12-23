"""Optional Playwright flow. Use only against a freshly seeded demo."""

import os

from playwright.sync_api import expect, sync_playwright

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.route("https://tile.openstreetmap.org/**", lambda route: route.fulfill(status=204))
    page.goto(os.getenv("WEB_URL", "http://localhost:8080"))
    page.locator(".heroAdd").wait_for(timeout=90000)

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    for width in (1360, 1024, 768, 414, 320, 390):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width

    button("See all").click()
    expect(page.locator(".dish")).to_have_count(12)
    page.locator(".dish img").evaluate_all(
        "(imgs) => Promise.all(imgs.map(i=>{i.loading='eager';return i.decode()}))"
    )
    search = page.get_by_role("searchbox")
    search.fill("Saffron Dum Biryani")
    expect(page.locator(".dish")).to_have_count(1)
    button("Clear search").click()
    button("Pizza").click()
    expect(page.locator(".picks h2")).to_have_text("Pizza picks")
    button("Clear").click()
    button("Add Double Crunch Burger to cart").click()
    expect(page.locator(".bag span")).to_have_text("1")
    button("Ask Miso").click()
    button("Save on my cart").click()
    expect(page.locator(".answer")).to_contain_text("save ₹130")
    page.locator(".suggest button").click()
    expect(page.locator(".modal")).to_contain_text("BBQ chicken burger")
    button("Place order").click()
    page.locator(".modal .status").wait_for()
    button("Close").click()
    button("Ask Miso").click()
    page.get_by_label("Message Miso").fill("Track my order")
    button("Send").click()
    button("View order").click()
    expect(page.locator(".modal .status")).to_have_text("delivered", timeout=90000)
    assert not errors, errors
    browser.close()
    print("PASS - Miso, cart swap, tracking and delivery")
