"""Visit the Streamlit Community Cloud app and wake it if it's asleep.

Community Cloud puts apps to sleep after 12 hours without traffic. A plain HTTP
GET doesn't count as traffic, so this opens the app in a real (headless) browser,
clicks "Yes, get this app back up!" if the sleep page is showing, and waits until
the Streamlit app has actually rendered.
"""
import os
import re
import sys

from playwright.sync_api import sync_playwright

URL = os.environ.get("APP_URL", "https://accord-navghar.streamlit.app")
WAKE = re.compile(r"get this app back up", re.I)
BOOT_TIMEOUT_S = 240


def wake_button(page):
    for frame in page.frames:
        btn = frame.get_by_role("button", name=WAKE)
        if btn.count():
            return btn.first
    return None


def app_rendered(page):
    return any(f.locator('[data-testid="stApp"]').count() for f in page.frames)


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto(URL, wait_until="domcontentloaded", timeout=90_000)
    page.wait_for_timeout(10_000)

    btn = wake_button(page)
    if btn:
        print("App was asleep: clicking the wake-up button")
        btn.click()
    else:
        print("App was already awake")

    ok = False
    for _ in range(BOOT_TIMEOUT_S // 5):
        if app_rendered(page):
            ok = True
            break
        page.wait_for_timeout(5_000)

    if ok:
        # Hold the session open briefly so the visit registers as real traffic.
        page.wait_for_timeout(20_000)
        print(f"App is up: {URL}")
    else:
        page.screenshot(path="wake-failure.png", full_page=True)
        print(f"App did not come up within {BOOT_TIMEOUT_S}s", file=sys.stderr)

    browser.close()
    sys.exit(0 if ok else 1)
