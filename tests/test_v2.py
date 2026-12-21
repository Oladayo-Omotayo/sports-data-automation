"""Version 2 tests: full tiebreakers, player events, CLI and alerting."""
import json

import pandas as pd
import pytest

from sports_data import cli
from sports_data.clean import matches_to_frame
from sports_data.players import (goal_event_coverage, goal_events_to_frame,
                                 minute_of_goal, top_scorers)
from sports_data.standings import compute_standings
from test_standings import raw_match

A, B, C, D = (1, "Alpha"), (2, "Beta"), (3, "Gamma"), (4, "Delta")


def test_head_to_head_points_breaks_tie():
    # Alpha and Beta finish level on points, goal difference and goals
    # scored; Alpha took 6 head-to-head points to Beta's 0.
    frame = matches_to_frame([
        raw_match(1, A, B, 1, 0), raw_match(2, B, A, 0, 1),   # H2H: A 6pts, B 0pts
        raw_match(3, B, C, 1, 0), raw_match(4, C, B, 0, 1),   # B recovers 6pts
        raw_match(5, C, A, 1, 0), raw_match(6, A, C, 0, 1),   # A drops 6pts; totals level
    ])
    table = compute_standings(frame)
    alpha = table[table.team == "Alpha"].iloc[0]
    beta = table[table.team == "Beta"].iloc[0]
    assert alpha.points == beta.points
    assert alpha.goal_diff == beta.goal_diff
    assert alpha.goals_for == beta.goals_for
    assert alpha.position < beta.position


def test_head_to_head_away_goals_breaks_tie():
    # Level on points/GD/GF and head-to-head points/GD; Beta scored more
    # away goals in the head-to-head meetings.
    frame = matches_to_frame([
        raw_match(1, A, B, 2, 2), raw_match(2, B, A, 1, 1),  # H2H pts/GD level, B away goals 2 vs A 1
        raw_match(3, A, C, 1, 0), raw_match(4, C, A, 0, 1),
        raw_match(5, B, C, 1, 0), raw_match(6, C, B, 0, 1),
    ])
    table = compute_standings(frame)
    assert list(table["team"])[:2] == ["Beta", "Alpha"]


def test_overall_away_goals_is_final_tiebreaker():
    # Identical head-to-head (two 1-1 draws); Alpha scored more away
    # goals overall against Gamma.
    frame = matches_to_frame([
        raw_match(1, A, B, 1, 1), raw_match(2, B, A, 1, 1),
        raw_match(3, C, A, 0, 3), raw_match(4, A, C, 0, 0),
        raw_match(5, B, C, 3, 0), raw_match(6, C, B, 0, 0),
    ])
    table = compute_standings(frame)
    alpha = table[table.team == "Alpha"].iloc[0]
    beta = table[table.team == "Beta"].iloc[0]
    assert alpha.points == beta.points and alpha.goal_diff == beta.goal_diff
    assert alpha.goals_for == beta.goals_for
    assert alpha.away_goals > beta.away_goals
    assert list(table["team"])[:2] == ["Alpha", "Beta"]


def _goal(gid, minute, scorer_id, name, team_id, penalty=False, own=False):
    return {"goalID": gid, "scoreTeam1": 0, "scoreTeam2": 0, "matchMinute": minute,
            "goalGetterID": scorer_id, "goalGetterName": name,
            "scoringTeamId": team_id, "isPenalty": penalty, "isOwnGoal": own,
            "isOvertime": False, "comment": None}


def test_goal_events_skip_placeholders_and_duplicates():
    match = raw_match(1, A, B, 2, 1)
    match["goals"] = [
        _goal(1, None, 0, "", None),                    # placeholder
        _goal(2, 10, 7, "Striker One", 1),
        _goal(3, 10, 7, "Striker One", 1),              # duplicate row
        _goal(4, 80, 7, "Striker One", 1, penalty=True),
        _goal(5, 88, 9, "Unlucky Defender", 2, own=True),
    ]
    events = goal_events_to_frame([match])
    assert len(events) == 3
    scorers = top_scorers(events)
    assert scorers.iloc[0]["scorer"] == "Striker One"
    assert scorers.iloc[0]["goals"] == 2 and scorers.iloc[0]["penalties"] == 1
    bands = minute_of_goal(events)
    assert bands.loc[bands.minute_band == "76-90", "goals"].iloc[0] == 2
    coverage = goal_event_coverage(events, total_goals=3)
    assert coverage["goal_event_coverage_pct"] == 100.0
    assert coverage["own_goals"] == 1


def test_cli_parses_season_list():
    assert cli._parse_int_list("2023,2024,2025") == [2023, 2024, 2025]


def test_mismatch_alert_writes_report(tmp_path, monkeypatch):
    monkeypatch.delenv("SPORTS_DATA_ALERT_WEBHOOK_URL", raising=False)
    check = pd.DataFrame([{"team": "Alpha", "all_match": True},
                          {"team": "Beta", "all_match": False}])
    alert = cli._alert_on_mismatch(check, "bl1", 2025, tmp_path)
    saved = json.loads((tmp_path / "reconciliation_alert.json").read_text())
    assert alert["teams_mismatched"] == ["Beta"]
    assert saved == alert


def test_cross_season_summary_shape():
    summaries = [
        {"league": "bl1", "season": 2024, "matches_finished": 306, "teams": 18,
         "total_goals": 959, "goals_per_match": 3.13, "home_wins": 1, "draws": 2,
         "away_wins": 3, "champion_or_leader": "X", "leader_points": 82,
         "top_scorer": "Y", "top_scorer_goals": 27,
         "goal_event_coverage_pct": 96.8, "reconciliation_all_match": True},
        {"league": "bl1", "season": 2023, "matches_finished": 306, "teams": 18,
         "total_goals": 985, "goals_per_match": 3.22, "home_wins": 1, "draws": 2,
         "away_wins": 3, "champion_or_leader": "Z", "leader_points": 90,
         "top_scorer": "Y", "top_scorer_goals": 34,
         "goal_event_coverage_pct": 98.4, "reconciliation_all_match": True},
    ]
    frame = cli.cross_season_summary(summaries)
    assert list(frame["season"]) == [2023, 2024]
