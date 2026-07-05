#!/usr/bin/env python3
"""Keep Streamlit apps awake by opening each in a headless browser and clicking
the wake-up button if the app is asleep.

A plain HTTP request is not always enough: a sleeping Streamlit Community Cloud
app returns a normal 200 page whose body only contains a "get this app back up"
button. We need a real browser to see that button and click it.

Exit code is 0 unless the script itself fails to set up (e.g. Playwright cannot
launch a browser). Individual app failures are logged and skipped.
"""

import sys

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

# Streamlit apps that may fall asleep and need a wake-up click.
STREAMLIT_URLS = [
    "https://mfabookvaluemodel.streamlit.app/",
    "https://sanketdesai358-svoe-app-esifax.streamlit.app/",
    "https://3-2-1-draft-lottery-gcghqzcccwonk87xvmxlsu.streamlit.app/",
    "https://foul-up-3.streamlit.app/",
]

# Static pages that only need a health check (load and confirm they respond).
HEALTH_CHECK_URLS = [
    "https://sanketdesai358.github.io/PersonalProjects/housing_market_dashboard.html?v=4",
]

# Text that Streamlit uses on its sleep screen. Matched case-insensitively.
# Streamlit changes the exact wording occasionally, so we keep several variants.
WAKE_BUTTON_TEXTS = [
    "Yes, get this app back up!",
    "get this app back up",
    "Wake up app",
    "Wake up",
    "back up",
]

# Timeouts (milliseconds).
NAV_TIMEOUT_MS = 45_000       # navigation / initial page load
WAKE_LOOK_TIMEOUT_MS = 8_000  # how long to look for a wake button
BOOT_WAIT_MS = 30_000         # how long to wait for the app to boot after clicking


def find_wake_button(page):
    """Return a locator for the first visible wake-up button, or None."""
    for text in WAKE_BUTTON_TEXTS:
        # get_by_text matches buttons, spans, links, etc. Streamlit's wake
        # control is a <button> but the clickable text can be nested.
        locator = page.get_by_text(text, exact=False)
        try:
            count = locator.count()
        except Exception:
            count = 0
        for i in range(count):
            item = locator.nth(i)
            try:
                if item.is_visible():
                    return item
            except Exception:
                continue
    # Fallback: any button whose accessible name mentions "app"/"up".
    try:
        button = page.get_by_role("button", name="get this app back up")
        if button.count() > 0 and button.first.is_visible():
            return button.first
    except Exception:
        pass
    return None


def wake_streamlit_app(page, url):
    """Visit a Streamlit app and click the wake button if present."""
    print(f"[CHECK] Checking URL: {url}", flush=True)
    try:
        page.goto(url, timeout=NAV_TIMEOUT_MS, wait_until="domcontentloaded")
    except PlaywrightTimeoutError:
        print(f"[FAIL] Navigation timed out for {url}, continuing", flush=True)
        return
    except Exception as exc:
        print(f"[FAIL] Could not load {url}: {exc}, continuing", flush=True)
        return

    # Give the sleep screen (or the app shell) a moment to render.
    try:
        page.wait_for_timeout(WAKE_LOOK_TIMEOUT_MS)
    except Exception:
        pass

    button = find_wake_button(page)
    if button is None:
        print(f"[OK] Already awake: {url}", flush=True)
        return

    print(f"[WAKE] Wake button found, clicking: {url}", flush=True)
    try:
        button.click(timeout=WAKE_LOOK_TIMEOUT_MS)
    except Exception as exc:
        print(f"[FAIL] Click failed for {url}: {exc}, continuing", flush=True)
        return

    # Wait for the app to boot so the wake request actually completes.
    try:
        page.wait_for_timeout(BOOT_WAIT_MS)
    except Exception:
        pass
    print(f"[WAKE] Wake attempted successfully: {url}", flush=True)


def health_check(page, url):
    """Load a static page and confirm it responds. No wake handling."""
    print(f"[CHECK] Checking URL (health check): {url}", flush=True)
    try:
        response = page.goto(url, timeout=NAV_TIMEOUT_MS, wait_until="domcontentloaded")
        status = response.status if response is not None else "unknown"
        if response is not None and response.ok:
            print(f"[OK] Health check passed ({status}): {url}", flush=True)
        else:
            print(f"[FAIL] Health check returned status {status}: {url}, continuing", flush=True)
    except PlaywrightTimeoutError:
        print(f"[FAIL] Health check timed out for {url}, continuing", flush=True)
    except Exception as exc:
        print(f"[FAIL] Health check error for {url}: {exc}, continuing", flush=True)


def main():
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                )
            )
            page = context.new_page()

            for url in STREAMLIT_URLS:
                try:
                    wake_streamlit_app(page, url)
                except Exception as exc:
                    print(f"[FAIL] Unexpected error for {url}: {exc}, continuing", flush=True)

            for url in HEALTH_CHECK_URLS:
                try:
                    health_check(page, url)
                except Exception as exc:
                    print(f"[FAIL] Unexpected error for {url}: {exc}, continuing", flush=True)

            context.close()
            browser.close()
    except Exception as exc:
        # A failure here means Playwright itself could not run — a real setup error.
        print(f"[ERROR] Fatal setup error: {exc}", flush=True)
        return 1

    print("[DONE] All URLs processed.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
