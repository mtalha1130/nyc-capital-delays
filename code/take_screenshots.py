"""Optional: take the README screenshots of the running app (reports/screenshots/).

Not part of the analysis. It needs Playwright, a browser-automation tool kept out of
requirements.txt so the hosted app stays lean (pip install playwright), and it drives the
Microsoft Edge that comes with Windows, so no browser download is needed. Every tab has its
own link (?tab=...), so the script opens each tab directly.

    streamlit run app.py --client.toolbarMode minimal     (in one terminal)
    python code/take_screenshots.py                         (in another)
"""
import sys
import time
from urllib.parse import quote

from playwright.sync_api import sync_playwright

import config as cfg

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8501"
OUT = cfg.PROJECT_ROOT / "reports" / "screenshots"


def open_tab(browser, tab, scheme, height):
    page = browser.new_page(viewport={"width": 1600, "height": height}, color_scheme=scheme)
    for attempt in range(30):                  # the app may still be starting
        try:
            page.goto(f"{URL}/?tab={quote(tab)}", wait_until="domcontentloaded")
            break
        except Exception:
            time.sleep(2)
    page.wait_for_selector("[data-testid='stMainBlockContainer'] h1", timeout=180_000)
    if tab == "Map":
        page.wait_for_selector("[data-testid='stDeckGlJsonChart'] canvas", timeout=180_000)
    page.wait_for_timeout(9000)                # map tiles, charts and the optimizer finish drawing
    return page


def clip(page, top, bottom, include_bottom=False):
    """Screenshot area from the top of one element down to the top (or bottom) of another,
    trimmed a few pixels at each side so the page's edge lines stay out of the picture."""
    main = page.locator("[data-testid='stMainBlockContainer']").bounding_box()
    y0 = top.bounding_box()["y"] - 12
    box = bottom.bounding_box()
    y1 = box["y"] + (box["height"] + 8 if include_bottom else -2)
    return {"x": main["x"] + 8, "y": y0, "width": main["width"] - 16, "height": y1 - y0}


def map_only(page, path):
    page.locator("[data-testid='stDeckGlJsonChart']").first.screenshot(path=path)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        for scheme in ["light", "dark"]:      # the landing view: the question, the calculator, the answer
            page = open_tab(browser, "Predict", scheme, 1000)
            page.screenshot(path=OUT / f"dashboard_overview_{scheme}.png")
            page.close()

        page = open_tab(browser, "Map", "dark", 1500)   # filters, KPI cards and the 3D map
        page.screenshot(path=OUT / "dashboard_map.png")
        page.get_by_text("Neighborhoods", exact=True).click()
        page.wait_for_timeout(8000)
        map_only(page, OUT / "dashboard_neighborhoods.png")
        page.close()

        page = open_tab(browser, "Map", "light", 1500)  # a borough close-up: pick Brooklyn in the filter
        page.locator("[data-testid='stMultiSelect']").first.click()
        page.keyboard.type("Brooklyn")
        page.keyboard.press("Enter")
        page.keyboard.press("Escape")
        page.wait_for_timeout(9000)
        map_only(page, OUT / "dashboard_brooklyn.png")
        page.close()

        page = open_tab(browser, "Where to step in", "light", 2600)  # tall window: the whole tab fits
        control = page.get_by_role("heading", name="Why step in: the slip rate is stable from release to release")
        page.screenshot(path=OUT / "dashboard_oversight.png",
                        clip=clip(page, page.get_by_text("Staff time for extra oversight"), control))
        page.screenshot(path=OUT / "dashboard_control.png",
                        clip=clip(page, control, page.get_by_text("Citywide. Each point compares"), include_bottom=True))
        page.close()

        page = open_tab(browser, "What's linked to delays", "light", 2600)
        page.screenshot(path=OUT / "dashboard_analysis.png",
                        clip=clip(page, page.get_by_role("heading", name="Which agencies' projects run latest"),
                                  page.get_by_text("Associations, not causes.").last, include_bottom=True))
        browser.close()
    for f in sorted(OUT.glob("*.png")):
        print(f"{f.relative_to(cfg.PROJECT_ROOT)}: {f.stat().st_size / 1e3:,.0f} KB")


if __name__ == "__main__":
    main()
