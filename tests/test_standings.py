import pandas as pd
import pytest

from sports_data.analytics import home_away_splits, team_form
from sports_data.clean import matches_to_frame
from sports_data.standings import compute_standings, reconcile


def raw_match(mid, home, away, hg, ag, finished=True, matchday=1):
    return {"matchID": mid, "matchDateTimeUTC": "2025-08-22T18:30:00Z",
            "group": {"groupOrderID": matchday},
            "team1": {"teamId": home[0], "teamName": home[1]},
            "team2": {"teamId": away[0], "teamName": away[1]},
            "matchIsFinished": finished,
            "matchResults": [
                {"resultTypeKind": "HalfTime", "pointsTeam1": 0, "pointsTeam2": 0},
                {"resultTypeKind": "After90Minutes", "pointsTeam1": hg, "pointsTeam2": ag}]}


A, B, C = (1, "Alpha"), (2, "Beta"), (3, "Gamma")


@pytest.fixture()
def matches():
    return matches_to_frame([
        raw_match(1, A, B, 3, 0),          # Alpha win
        raw_match(2, B, C, 1, 1),          # draw
        raw_match(3, C, A, 0, 2),          # Alpha away win
        raw_match(4, A, C, 0, 0, finished=False),  # unplayed, ignored
    ])


def test_full_time_score_used_not_half_time(matches):
    assert matches.loc[matches.match_id == 1, "home_goals"].iloc[0] == 3


def test_standings_points_and_order(matches):
    table = compute_standings(matches)
    assert list(table["team"]) == ["Alpha", "Gamma", "Beta"]
    assert list(table["points"]) == [6, 1, 1]  # Gamma ahead of Beta on goal difference
    assert table.iloc[0]["goal_diff"] == 5


def test_goal_difference_tiebreak():
    frame = matches_to_frame([raw_match(1, A, B, 1, 0), raw_match(2, C, B, 4, 0),
                              raw_match(3, A, C, 0, 0)])
    table = compute_standings(frame)
    # Alpha and Gamma both 4 pts; Gamma's +4 goal difference beats Alpha's +1.
    assert list(table["team"])[:2] == ["Gamma", "Alpha"]


def test_reconciliation_flags_mismatch(matches):
    computed = compute_standings(matches)
    official = computed.copy()
    assert reconcile(computed, official)["all_match"].all()
    official.loc[0, "points"] = 99
    assert not reconcile(computed, official)["all_match"].all()


def test_duplicate_match_id_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        matches_to_frame([raw_match(1, A, B, 1, 0), raw_match(1, A, B, 2, 0)])


def test_finished_without_result_rejected():
    bad = raw_match(1, A, B, 1, 0)
    bad["matchResults"] = []
    with pytest.raises(ValueError, match="no full-time"):
        matches_to_frame([bad])


def test_form_and_splits(matches):
    form = team_form(matches)
    assert form.loc[form.team == "Alpha", "form_last5"].iloc[0] == "WW"
    splits = home_away_splits(matches)
    alpha = splits[splits.team == "Alpha"].iloc[0]
    assert alpha["home_points"] == 3 and alpha["away_points"] == 3
