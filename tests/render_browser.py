"""Test a single public origin, cold-start recovery, city selection and delivery."""

import os
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

url = os.getenv("WEB_URL", "http://127.0.0.1:10000")
origin = urlsplit(url).netloc

with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1366, "height": 633})
    page.set_default_timeout(15000)
    errors = []
    sockets = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("websocket", lambda ws: sockets.append(ws.url))
    page.route("https://tile.openstreetmap.org/**", lambda r: r.fulfill(status=204))
    calls = []

    def cold_start(route):
        calls.append(route.request.url)
        if len(calls) == 1:
            route.fulfill(status=503, body="Waking up")
        else:
            route.continue_()

    page.route("**/api/storefront?*", cold_start)
    page.goto(url)
    expect(page.locator(".outage")).to_be_visible(timeout=90000)
    expect(page.locator(".heroAdd")).to_be_visible(timeout=30000)
    assert len(calls) == 2 and all(urlsplit(x).netloc == origin for x in calls)
    assert not page.locator(".outage").count()
    assert page.request.get(url + "/health").json() == {"ok": True}
    assert page.request.get(url + "/metrics").status == 404
    page.locator(".place").click()
    page.get_by_label("Service area").select_option(label="Indiranagar, Bengaluru")
    page.get_by_text("Save delivery location", exact=True).click()
    expect(page.locator(".place")).to_contain_text("Bengaluru")
    expect(page.locator(".heroAdd")).to_be_visible()
    page.reload()
    expect(page.locator(".place")).to_contain_text("Bengaluru")
    page.locator(".heroAdd").click()
    expect(page.locator(".bag span")).to_have_text("1")
    page.locator(".bag").click()
    expect(page.locator(".modal")).to_contain_text("Basil Margherita")
    page.get_by_text("Place order", exact=True).click()
    expect(page.locator(".modal")).to_contain_text("Bengaluru")
    expect(page.locator(".status")).to_have_text("delivered", timeout=90000)
    assert sockets and all(urlsplit(x).netloc == origin for x in sockets)
    assert not errors, errors
    b.close()
    print(
        "PASS - simulated 503, automatic recovery, same host, location persistence and Bengaluru delivery"
    )
