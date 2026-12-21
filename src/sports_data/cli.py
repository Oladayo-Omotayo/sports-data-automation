"""Command-line pipeline: collect -> clean -> recompute -> reconcile -> report.

Examples:
    python -m sports_data.cli --league bl1 --season 2025
    python -m sports_data.cli --league bl1 --seasons 2023,2024,2025
    python -m sports_data.cli --leagues bl1,bl2 --season 2025
    python -m sports_data.cli --league bl1 --season 2025 --matchday

Scheduled/live mode: ``--matchday`` shortens the cache TTL to two minutes
(override with ``--cache-ttl-seconds``). If reconciliation against the
official table fails, the run writes ``reconciliation_alert.json`` next to
the outputs, logs an error, optionally POSTs the alert JSON to the URL in
the ``SPORTS_DATA_ALERT_WEBHOOK_URL`` environment variable (no secret is
stored in this repository; set it in your scheduler/CI secrets), and
exits non-zero so cron/CI surfaces the failure.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import requests

from .analytics import home_away_splits, season_summary, team_form
from .charts import (attack_defence_chart, cross_season_chart, home_away_chart,
                     minute_of_goal_chart, points_chart, top_scorers_chart)
from .clean import matches_to_frame, official_table_to_frame
from .client import OpenLigaDBClient
from .players import goal_event_coverage, goal_events_to_frame, minute_of_goal, top_scorers
from .standings import compute_standings, reconcile

log = logging.getLogger(__name__)
DEFAULT_CACHE_TTL = 3600
MATCHDAY_CACHE_TTL = 120


class ReconciliationError(RuntimeError):
    """Raised when the recomputed table disagrees with the official one."""


def _alert_on_mismatch(check: pd.DataFrame, league: str, season: int, outdir: Path) -> dict:
    mismatched = check[~check["all_match"]]
    alert = {
        "alert": "reconciliation_mismatch",
        "league": league,
        "season": season,
        "teams_mismatched": mismatched["team"].tolist(),
        "detail": "Recomputed standings disagree with the official table; "
                  "see reconciliation.csv for per-column flags.",
    }
    (outdir / "reconciliation_alert.json").write_text(
        json.dumps(alert, indent=2), encoding="utf-8")
    log.error("RECONCILIATION MISMATCH %s %s: %s", league, season, alert["teams_mismatched"])
    webhook = os.environ.get("SPORTS_DATA_ALERT_WEBHOOK_URL")
    if webhook:
        try:
            requests.post(webhook, json=alert, timeout=10).raise_for_status()
            log.info("mismatch alert posted to configured webhook")
        except requests.RequestException as exc:  # alerting must not mask the failure
            log.error("webhook alert failed: %s", exc)
    return alert


def run(league: str, season: int, outdir: Path, figdir: Path,
        cache_ttl_seconds: int = DEFAULT_CACHE_TTL,
        client: OpenLigaDBClient | None = None) -> dict:
    client = client or OpenLigaDBClient(cache_ttl_seconds=cache_ttl_seconds)
    raw_matches = client.match_data(league, season)
    matches = matches_to_frame(raw_matches)
    official = official_table_to_frame(client.league_table(league, season))
    standings = compute_standings(matches)
    check = reconcile(standings, official)
    form = team_form(matches)
    splits = home_away_splits(matches)
    events = goal_events_to_frame(raw_matches)
    scorers = top_scorers(events)
    bands = minute_of_goal(events)
    summary = season_summary(matches)
    summary.update({
        "league": league,
        "season": season,
        "reconciliation_all_match": bool(check["all_match"].all()),
        "teams_reconciled": int(check["all_match"].sum()),
        "champion_or_leader": str(standings.iloc[0]["team"]),
        "leader_points": int(standings.iloc[0]["points"]),
        **goal_event_coverage(events, summary["total_goals"]),
        "top_scorer": str(scorers.iloc[0]["scorer"]) if len(scorers) else None,
        "top_scorer_goals": int(scorers.iloc[0]["goals"]) if len(scorers) else 0,
    })

    outdir.mkdir(parents=True, exist_ok=True)
    figdir.mkdir(parents=True, exist_ok=True)
    matches.to_csv(outdir / "matches_clean.csv", index=False)
    standings.to_csv(outdir / "standings_recomputed.csv", index=False)
    check.to_csv(outdir / "reconciliation.csv", index=False)
    form.to_csv(outdir / "form_last5.csv", index=False)
    splits.to_csv(outdir / "home_away_splits.csv", index=False)
    events.to_csv(outdir / "goal_events.csv", index=False)
    scorers.to_csv(outdir / "top_scorers.csv", index=False)
    bands.to_csv(outdir / "minute_of_goal.csv", index=False)
    (outdir / "season_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    with sqlite3.connect(outdir / "sports_data.sqlite") as conn:
        matches.to_sql("matches", conn, if_exists="replace", index=False)
        standings.to_sql("standings", conn, if_exists="replace", index=False)
        form.to_sql("form_last5", conn, if_exists="replace", index=False)
        scorers.to_sql("top_scorers", conn, if_exists="replace", index=False)
    season_label = f"{league.upper()} {season}/{(season + 1) % 100:02d}"
    points_chart(standings, figdir / "points_by_team.svg")
    home_away_chart(splits, figdir / "home_vs_away_points.svg")
    attack_defence_chart(standings, figdir / "attack_vs_defence.svg")
    if len(scorers):
        top_scorers_chart(scorers, figdir / "top_scorers.svg",
                          f"Top scorers — {season_label}")
    minute_of_goal_chart(bands, figdir / "minute_of_goal.svg",
                         f"When goals are scored — {season_label}")
    if not summary["reconciliation_all_match"]:
        _alert_on_mismatch(check, league, season, outdir)
        raise ReconciliationError(
            f"{league} {season}: recomputed table disagrees with official table "
            f"for {summary['teams'] - summary['teams_reconciled']} team(s); "
            f"see {outdir / 'reconciliation_alert.json'}")
    log.info("done: %s", summary)
    return summary


def cross_season_summary(summaries: list[dict]) -> pd.DataFrame:
    """One row per league-season, for trend comparison across seasons."""
    columns = ["league", "season", "matches_finished", "teams", "total_goals",
               "goals_per_match", "home_wins", "draws", "away_wins",
               "champion_or_leader", "leader_points", "top_scorer",
               "top_scorer_goals", "goal_event_coverage_pct",
               "reconciliation_all_match"]
    return pd.DataFrame(summaries)[columns].sort_values(["league", "season"]).reset_index(drop=True)


def _parse_int_list(text: str) -> list[int]:
    return [int(part) for part in text.split(",") if part.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--league", default="bl1", help="OpenLigaDB league shortcut (default bl1)")
    parser.add_argument("--leagues", help="comma-separated leagues, e.g. bl1,bl2 (overrides --league)")
    parser.add_argument("--season", type=int, default=2025, help="season start year (default 2025)")
    parser.add_argument("--seasons", help="comma-separated seasons, e.g. 2023,2024,2025 (overrides --season)")
    parser.add_argument("--outdir", type=Path, default=Path("outputs"))
    parser.add_argument("--figdir", type=Path, default=Path("figures"))
    parser.add_argument("--cache-ttl-seconds", type=int, default=None,
                        help="cache lifetime; use a short value on matchdays")
    parser.add_argument("--matchday", action="store_true",
                        help=f"live mode: cache TTL {MATCHDAY_CACHE_TTL}s unless overridden")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    leagues = [p.strip() for p in args.leagues.split(",") if p.strip()] if args.leagues else [args.league]
    seasons = _parse_int_list(args.seasons) if args.seasons else [args.season]
    ttl = args.cache_ttl_seconds
    if ttl is None:
        ttl = MATCHDAY_CACHE_TTL if args.matchday else DEFAULT_CACHE_TTL
    multi = len(leagues) * len(seasons) > 1
    summaries = []
    try:
        for league in leagues:
            for season in seasons:
                outdir = args.outdir / league / str(season) if multi else args.outdir
                figdir = args.figdir / league / str(season) if multi else args.figdir
                summaries.append(run(league, season, outdir, figdir, cache_ttl_seconds=ttl))
    except ReconciliationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if multi:
        frame = cross_season_summary(summaries)
        args.outdir.mkdir(parents=True, exist_ok=True)
        frame.to_csv(args.outdir / "cross_season_summary.csv", index=False)
        (args.outdir / "cross_season_summary.json").write_text(
            json.dumps(summaries, indent=2), encoding="utf-8")
        for league, group in frame.groupby("league"):
            if len(group) > 1:
                args.figdir.mkdir(parents=True, exist_ok=True)
                cross_season_chart(group, args.figdir / f"goals_per_match_{league}.svg",
                                   f"Goals per match by season — {league.upper()}")
        print(frame.to_string(index=False))
    else:
        print(json.dumps(summaries[0], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
