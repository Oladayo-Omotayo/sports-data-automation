"""Command-line pipeline: collect -> clean -> recompute -> reconcile -> report.

Examples:
    python -m sports_data.cli --league bl1 --season 2025
    python -m sports_data.cli --league bl1 --season 2025 --outdir outputs
"""
from __future__ import annotations

import argparse
import json
import logging
import sqlite3
from pathlib import Path

from .analytics import home_away_splits, season_summary, team_form
from .charts import attack_defence_chart, home_away_chart, points_chart
from .clean import matches_to_frame, official_table_to_frame
from .client import OpenLigaDBClient
from .standings import compute_standings, reconcile

log = logging.getLogger(__name__)


def run(league: str, season: int, outdir: Path, figdir: Path) -> dict:
    client = OpenLigaDBClient()
    matches = matches_to_frame(client.match_data(league, season))
    official = official_table_to_frame(client.league_table(league, season))
    standings = compute_standings(matches)
    check = reconcile(standings, official)
    form = team_form(matches)
    splits = home_away_splits(matches)
    summary = season_summary(matches)
    summary["reconciliation_all_match"] = bool(check["all_match"].all())
    summary["teams_reconciled"] = int(check["all_match"].sum())
    summary["champion_or_leader"] = str(standings.iloc[0]["team"])
    summary["leader_points"] = int(standings.iloc[0]["points"])

    outdir.mkdir(parents=True, exist_ok=True)
    figdir.mkdir(parents=True, exist_ok=True)
    matches.to_csv(outdir / "matches_clean.csv", index=False)
    standings.to_csv(outdir / "standings_recomputed.csv", index=False)
    check.to_csv(outdir / "reconciliation.csv", index=False)
    form.to_csv(outdir / "form_last5.csv", index=False)
    splits.to_csv(outdir / "home_away_splits.csv", index=False)
    (outdir / "season_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    with sqlite3.connect(outdir / "sports_data.sqlite") as conn:
        matches.to_sql("matches", conn, if_exists="replace", index=False)
        standings.to_sql("standings", conn, if_exists="replace", index=False)
        form.to_sql("form_last5", conn, if_exists="replace", index=False)
    points_chart(standings, figdir / "points_by_team.svg")
    home_away_chart(splits, figdir / "home_vs_away_points.svg")
    attack_defence_chart(standings, figdir / "attack_vs_defence.svg")
    log.info("done: %s", summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--league", default="bl1", help="OpenLigaDB league shortcut (default bl1)")
    parser.add_argument("--season", type=int, default=2025, help="season start year (default 2025)")
    parser.add_argument("--outdir", type=Path, default=Path("outputs"))
    parser.add_argument("--figdir", type=Path, default=Path("figures"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    summary = run(args.league, args.season, args.outdir, args.figdir)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
