"""Optional: take the README screenshots of the running dashboard (reports/screenshots/).

Not part of the analysis. It needs Playwright, a browser-automation tool kept out of
requirements.txt so the hosted app stays lean (pip install playwright), and it drives the
Microsoft Edge that comes with Windows, so no browser download is needed.

    streamlit run app.py --client.toolbarMode minimal     (in one terminal)
    python code/take_screenshots.py                         (in another)
"""
import sys
import time

from playwright.sync_api import sync_playwright

import config as cfg

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8501"
OUT = cfg.PROJECT_ROOT / "reports" / "screenshots"


def open_app(browser, scheme, height):
    page = browser.new_page(viewport={"width": 1600, "height": height}, color_scheme=scheme)
    for attempt in range(30):                  # the app may still be starting
        try:
            page.goto(URL, wait_until="domcontentloaded")
            break
        except Exception:
            time.sleep(2)
    page.wait_for_selector("[data-testid='stDeckGlJsonChart'] canvas", timeout=180_000)
    page.wait_for_selector("text=Value of one more staff hour", timeout=180_000)
    page.wait_for_timeout(9000)                # map tiles and charts finish drawing
    return page


def section(page, heading, next_heading):
    """Screenshot area from one section heading down to the next one."""
    main = page.locator("[data-testid='stMainBlockContainer']").bounding_box()
    top = page.get_by_role("heading", name=heading).bounding_box()["y"] - 12
    bottom = page.get_by_role("heading", name=next_heading).bounding_box()["y"] - 2
    # trim a few pixels at each side so the page's edge lines stay out of the picture
    return {"x": main["x"] + 8, "y": top, "width": main["width"] - 16, "height": bottom - top}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        for scheme in ["light", "dark"]:      # the top of the page (down to the map legend), in both themes
            page = open_app(browser, scheme, 1200)
            page.screenshot(path=OUT / f"dashboard_overview_{scheme}.png")
            page.close()

        page = open_app(browser, "dark", 1100)  # the Neighborhoods view of the map
        page.get_by_text("Neighborhoods", exact=True).click()
        page.wait_for_timeout(8000)
        page.locator("[data-testid='stDeckGlJsonChart']").first.screenshot(path=OUT / "dashboard_neighborhoods.png")
        page.close()

        page = open_app(browser, "light", 3000)  # tall window: every section fits without scrolling
        page.screenshot(path=OUT / "dashboard_analysis.png",
                        clip=section(page, "Analyze: what slip is associated with",
                                     "Control: is the slip rate stable from release to release?"))
        about = page.get_by_text("About the data, definitions and limitations").bounding_box()
        control = section(page, "Control: is the slip rate stable from release to release?",
                          "Analyze: what slip is associated with")
        control["height"] = about["y"] - 16 - control["y"]
        page.screenshot(path=OUT / "dashboard_control.png", clip=control)

        # a borough close-up: pick Brooklyn in the sidebar, then capture just the map
        page.locator("[data-testid='stSidebar'] [data-testid='stMultiSelect']").first.click()
        page.keyboard.type("Brooklyn")
        page.keyboard.press("Enter")
        page.keyboard.press("Escape")
        page.wait_for_timeout(9000)
        page.locator("[data-testid='stDeckGlJsonChart']").first.screenshot(path=OUT / "dashboard_brooklyn.png")
        browser.close()
    for f in sorted(OUT.glob("*.png")):
        print(f"{f.relative_to(cfg.PROJECT_ROOT)}: {f.stat().st_size / 1e3:,.0f} KB")


if __name__ == "__main__":
    main()
