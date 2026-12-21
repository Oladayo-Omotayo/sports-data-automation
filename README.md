# Sports Data Automation: Collecting, Checking and Analysing Football Results

## In plain English

**The problem.** Sports businesses — media sites, fantasy games, analytics
teams, fan apps — live or die by fast, correct results data. Collecting it
by hand is slow and error-prone, and a single wrong score quietly corrupts
every table, chart and report built on top of it. The professional solution
is an automated pipeline that collects the data politely, checks it
strictly, and proves its own output is right before anyone relies on it.

**The data.** The complete 2025/26 German Bundesliga season from
OpenLigaDB, a free public sports-data API: all **306 matches** between
**18 teams**, with kickoff times, matchdays and half-time and full-time
scores, plus the provider's official league table. No data is stored in
this repository as raw downloads — the pipeline fetches it fresh from the
source, with caching so repeat runs do not re-hit the API.

**What I did, step by step:**

1. **Collected the data automatically** with a Python `requests` client
   built for production manners: retries with backoff on transient
   failures, a minimum gap between requests, an on-disk cache, a
   descriptive user agent, and proper logging.
2. **Cleaned and validated it** — flattened the nested JSON to one row per
   match, kept only the full-time score for table purposes, and made
   validation strict: a finished match with no full-time result, a
   duplicated match ID, or a negative score stops the pipeline loudly
   instead of corrupting results silently.
3. **Rebuilt the league table from scratch** from the 306 results, using
   football's scoring rules: 3 points for a win, 1 for a draw, 0 for a
   loss, with goal difference and then goals scored separating teams level
   on points.
4. **Proved the rebuild is correct** by reconciling every column —
   position, played, won, drawn, lost, goals for/against, goal difference
   and points — against the provider's official table.
5. **Analysed form and home/away strength**, and wrote everything out as
   tidy CSV files, a SQLite database and charts, all from one command.

![Workflow](figures/workflow.svg)

**What I found.**

- **The reconciliation is exact: 18 of 18 teams match the official table
  on every column.** The automated pipeline reproduces the official
  standings perfectly from raw results — the strongest possible evidence
  that the collection and scoring logic are correct.
- **Bayern München won the league by 16 points** (89 points, 28 wins, 1
  defeat, 122 goals scored), ahead of Borussia Dortmund on 73. Bayern
  actually earned *more* points away from home (45) than at home (44) —
  the mark of a dominant side. Dortmund, interestingly, had the league's
  tightest defence (34 conceded, fewer than Bayern's 36) but scored 52
  fewer goals.
- **It was a high-scoring season: 990 goals, 3.24 per match.** Home teams
  won 134 matches (44%), 75 were drawn (24%) and away teams won 97 (32%)
  — home advantage is real but far from decisive. At the bottom, FC
  St. Pauli and Heidenheim were relegated on 26 points, with Wolfsburg
  (29) in the relegation play-off place, three points behind Werder
  Bremen in safety.
- **Form at the finish:** Bayern also closed the season strongest
  (WWDWW, 13 points from the last five), while Augsburg and Hoffenheim
  took 10 from their last five.

![Points by team](figures/points_by_team.svg)

![Home vs away points](figures/home_vs_away_points.svg)

**What this means for a client.** This is the pattern behind reliable
sports-data products: find the real API behind a service, collect from it
politely and resiliently, validate strictly, and build in an independent
reconciliation check so errors surface immediately rather than in a
customer's report. The same pipeline shape — API client, validation,
recomputation, reconciliation, scheduled outputs — transfers directly to
any league, competition or results feed a business depends on, and the
form and home/away analytics show how raw results become decision-ready
insight.

---

## Technical detail

### Data source and licence

| Source | What | Terms |
|---|---|---|
| [OpenLigaDB API](https://api.openligadb.de) (`/getmatchdata/bl1/2025`, `/getbltable/bl1/2025`) | Bundesliga 2025/26 fixtures/results and official table | Free public API, no key required; attribution to [OpenLigaDB](https://www.openligadb.de) |

How the endpoints were inspected and verified — browser developer tools
Network-tab workflow, Postman/Insomnia probing, and the payload quirks
that shaped the code — is documented in
[`docs/api-reverse-engineering.md`](docs/api-reverse-engineering.md).
Ethical-use boundaries (public data only, polite automation, no betting
automation) are in [`docs/ethics-and-terms.md`](docs/ethics-and-terms.md).

### How to run

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m sports_data.cli --league bl1 --season 2025
```

This fetches (or reuses the cache in `data/cache/`), cleans, recomputes,
reconciles and writes:

- `outputs/matches_clean.csv` — one validated row per match
- `outputs/standings_recomputed.csv` — the rebuilt league table
- `outputs/reconciliation.csv` — recomputed vs official, per column
- `outputs/form_last5.csv`, `outputs/home_away_splits.csv`
- `outputs/season_summary.json`, `outputs/sports_data.sqlite`
- `figures/*.svg` — points, home-vs-away and attack-vs-defence charts

Any OpenLigaDB league/season works the same way, e.g.
`--league bl2 --season 2025`.

### Code structure

| Module | Responsibility |
|---|---|
| `src/sports_data/client.py` | `requests` client: retry/backoff, rate-limit courtesy, TTL disk cache, logging |
| `src/sports_data/clean.py` | Nested JSON → validated DataFrames; strict failure on bad payloads |
| `src/sports_data/standings.py` | Table recomputation (3/1/0, goal-difference and goals-scored tiebreaks) and reconciliation |
| `src/sports_data/analytics.py` | Last-5 form, home/away splits, season summary |
| `src/sports_data/charts.py` | Colour-blind-safe SVG charts |
| `src/sports_data/cli.py` | One-command pipeline (CSV + SQLite + charts) |
| `examples/playwright_extract.py` | Playwright example for JavaScript-rendered public pages, with ethical-use notes |

### Browser automation

Some sports pages render tables with JavaScript, so a plain HTTP request
returns an empty shell. `examples/playwright_extract.py` demonstrates the
headless-browser approach (Playwright) for reading a public page's
rendered structure, with the rules that keep it legitimate: public pages
only, check robots.txt/terms first, one polite request, and always prefer
an official API when one exists — as the main pipeline does here.
Selenium follows the same pattern where a team standardises on it.

### Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q   # 8 passed
```

Tests cover full-time vs half-time score selection, points and
goal-difference tiebreaks, reconciliation mismatch detection, duplicate
and malformed payload rejection, form/split analytics, and client
caching/URL construction with a fake session (no network needed).

### Limitations and next steps

- Tiebreakers stop at goal difference and goals scored; the Bundesliga's
  deeper rules (head-to-head, away goals in head-to-head, play-off) would
  be added before relying on the table in a season decided that finely.
  They did not affect this season's reconciliation.
- The pipeline is a batch job; for live matchdays it would run on a
  schedule (cron/CI) with the cache TTL shortened, and alert on any
  reconciliation mismatch.
- Player-level events (goalscorers are present in the payload) are a
  natural extension: top-scorer tables and minute-of-goal analysis.
