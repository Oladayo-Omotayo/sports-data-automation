# Ethical use and terms

- **Public data only.** This project uses the free public OpenLigaDB API.
  No login, paywall, or access-control bypass is involved anywhere.
- **No betting automation.** The project collects and analyses sports
  results (fixtures, scores, standings, form). It does not scrape odds,
  place bets, or automate any gambling activity.
- **Polite automation.** Requests are cached, spaced at least one second
  apart, retried only on transient errors with backoff, and identified
  with a descriptive User-Agent.
- **Browser automation example.** `examples/playwright_extract.py`
  demonstrates reading a public page's rendered structure. Before
  adapting it to any site, check that site's robots.txt and terms of
  service, and prefer an official API whenever one exists.
- **Attribution.** Match and table data: OpenLigaDB
  (<https://www.openligadb.de>), used under its published terms.
