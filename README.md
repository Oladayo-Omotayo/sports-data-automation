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
   the full Bundesliga (DFL) scoring and tiebreaker rules: 3 points for a
   win, 1 for a draw, 0 for a loss; teams level on points are separated by
   goal difference, goals scored, the head-to-head comparison (points,
   then goal difference), head-to-head away goals, and finally total away
   goals.
4. **Proved the rebuild is correct** by reconciling every column —
   position, played, won, drawn, lost, goals for/against, goal difference
   and points — against the provider's official table.
5. **Analysed form, home/away strength and the players** — top scorers
   and when in matches goals are scored — and wrote everything out as tidy
   CSV files, a SQLite database and charts, all from one command. The same
   pipeline now runs across **multiple seasons and leagues**, and is ready
   **to schedule during match windows**, raising an alert and failing loudly
   if its table ever disagrees with the official one.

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
- **Harry Kane scored 36 goals** (10 of them penalties) — nearly double
  the next scorer, Deniz Undav on 19. Named goal events cover 988 of the
  season's 990 goals (99.8%), so the player analysis is near-complete;
  coverage is always reported because it is much patchier in lower
  leagues (see below).
- **Goals come late:** the busiest 15-minute band is 76-90 (205 goals,
  20.7% of timed goals), with another 42 in stoppage time, against 110 in
  the opening quarter-hour. 75 goals were penalties and 16 were own goals.
- **Across three Bundesliga seasons** (2023/24-2025/26, 918 matches,
  2,934 goals) scoring stayed high at 3.13-3.24 goals per match, Kane was
  top scorer every season (34, 27, then 36), and the recomputed table
  reconciled exactly in **every** season. The pipeline also verified
  Bundesliga 2 in 2025/26 (306 matches, 897 goals, Schalke champions on
  70 points, exact reconciliation), though its named goal events cover
  only 70.0% of goals, so player rankings there are indicative only.

![Points by team](figures/points_by_team.svg)

![Home vs away points](figures/home_vs_away_points.svg)

![Top scorers](figures/top_scorers.svg)

![When goals are scored](figures/minute_of_goal.svg)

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
# three seasons at once, with a cross-season summary and trend chart:
PYTHONPATH=src python -m sports_data.cli --league bl1 --seasons 2023,2024,2025
# another league (Bundesliga 2 verified complete for 2025/26):
PYTHONPATH=src python -m sports_data.cli --leagues bl1,bl2 --season 2025
# live matchday mode (two-minute cache; --cache-ttl-seconds overrides):
PYTHONPATH=src python -m sports_data.cli --league bl1 --season 2025 --matchday
```

This fetches (or reuses the cache in `data/cache/`), cleans, recomputes,
reconciles and writes:

- `outputs/matches_clean.csv` — one validated row per match
- `outputs/standings_recomputed.csv` — the rebuilt league table
- `outputs/reconciliation.csv` — recomputed vs official, per column
- `outputs/form_last5.csv`, `outputs/home_away_splits.csv`
- `outputs/goal_events.csv`, `outputs/top_scorers.csv`,
  `outputs/minute_of_goal.csv` — player-level analysis with coverage
  reported in the summary
- `outputs/season_summary.json`, `outputs/sports_data.sqlite`
- `figures/*.svg` — points, home-vs-away, attack-vs-defence, top-scorer
  and minute-of-goal charts

Multi-season/multi-league runs write per-league-season subfolders plus
`outputs/cross_season_summary.csv` and a goals-per-match trend chart.
Verified complete (all fixtures finished, official table present, exact
reconciliation): Bundesliga 2023/24, 2024/25 and 2025/26, and Bundesliga 2
2025/26. Bundesliga 3 2025/26 also returns a complete fixture list and
table (380 matches, 20 teams), but named goal events cover under half its
goals, so it is not used for player analysis here.

### Scheduled / live mode and mismatch alerts

The ready-to-enable workflow in `docs/scheduled-pipeline.yml.example`
(copy it to `.github/workflows/scheduled-pipeline.yml` to activate) runs the pipeline on a cron
schedule around typical Bundesliga match windows (Friday evening,
Saturday and Sunday afternoons, UTC) and on manual dispatch, using
`--matchday` so the cache TTL drops from one hour to two minutes. If the
recomputed table ever disagrees with the official table, the run writes
`outputs/reconciliation_alert.json`, logs the mismatched teams, exits
non-zero (failing the CI job), and — if the
`SPORTS_DATA_ALERT_WEBHOOK_URL` environment variable/secret is set —
POSTs the alert JSON to that webhook. No secret is stored in this
repository. The workflow file is included for the owner to enable;
nothing runs externally from this codebase alone.

### Code structure

| Module | Responsibility |
|---|---|
| `src/sports_data/client.py` | `requests` client: retry/backoff, rate-limit courtesy, TTL disk cache, logging |
| `src/sports_data/clean.py` | Nested JSON → validated DataFrames; strict failure on bad payloads |
| `src/sports_data/standings.py` | Table recomputation with the full DFL tiebreaker chain (goal difference, goals scored, head-to-head points/goal difference/away goals, total away goals) and reconciliation |
| `src/sports_data/players.py` | Goal-event parsing (placeholder/duplicate-safe), top scorers, minute-of-goal bands, coverage reporting |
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
python -m pytest -q   # 15 passed
```

Tests cover full-time vs half-time score selection, the full tiebreaker
chain with synthetic tied scenarios (head-to-head points, head-to-head
away goals, total away goals), reconciliation mismatch detection and
alert reporting, duplicate and malformed payload rejection, goal-event
placeholder/duplicate handling, form/split analytics, cross-season
summary shape, and client caching/URL construction with a fake session
(no network needed).

### Limitations and next steps

- If teams are still level after total away goals, the DFL stages a
  deciding match at a neutral venue; no computation can settle that, so
  the code falls back to alphabetical order purely for determinism. The
  head-to-head criteria are applied as a mini-league among all tied
  teams, which matches the two-team case exactly.
- Player analysis depends on the provider's named goal events. Coverage
  is 99.8% of goals for Bundesliga 2025/26 but 70.0% for Bundesliga 2 and
  under half for Bundesliga 3, so lower-league scorer rankings are
  indicative only; coverage is reported in every summary.
- Scheduled mode is a workflow file plus alerting hooks; enabling it,
  choosing alert destinations and watching failures remain the owner's
  operational responsibility. A small dashboard over the CSV/SQLite
  outputs is the natural next step for non-technical users.
