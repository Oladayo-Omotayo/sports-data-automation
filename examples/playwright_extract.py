"""Playwright example: extract structured data from a public web page.

Why this exists: some sports pages render their tables with JavaScript,
so a plain HTTP request returns an empty shell. A headless browser
(Playwright) loads the page the way a person would and lets you read the
rendered DOM. This example reads the public OpenLigaDB website's league
page structure (headings/links) to demonstrate the technique.

Ethical-use rules followed here, and required for any adaptation:
- public pages only; no login, no paywall or access-control bypass;
- check the site's robots.txt and terms before automating against it,
  and stop if automated access is disallowed;
- one page, one request, with a descriptive user agent - no hammering;
- prefer an official API whenever one exists (as it does here: the main
  pipeline uses the OpenLigaDB API, not browser scraping).

Install:  pip install playwright && playwright install chromium
Run:      python examples/playwright_extract.py
"""
from playwright.sync_api import sync_playwright

URL = "https://www.openligadb.de/"  # public homepage of the data provider


def extract_page_structure(url: str = URL) -> dict:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent="sports-data-automation/1.0 (portfolio example)")
        page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        data = {
            "title": page.title(),
            "headings": page.locator("h1, h2").all_inner_texts()[:10],
            "links": page.locator("a").count(),
        }
        browser.close()
    return data


if __name__ == "__main__":
    print(extract_page_structure())
