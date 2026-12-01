import pandas as pd
import pytest

from analytics import (
    SURFACES, DataContractError, filter_players, nationality_breakdown, normalize, summarize,
)
from conftest import PLAYER_COLUMNS


def test_rates_are_weighted_by_played_matches(view_data):
    players, _ = view_data
    totals = summarize(players, "country").set_index("country")
    assert totals.loc["AAA", "played"] == 11
    assert totals.loc["AAA", "win_rate"] == pytest.approx(8 / 11)
    assert pd.isna(players.loc[players["surface"] == "Grass", "win_rate"].item())


def test_filters_intersect_and_handle_empty_results(view_data):
    players, _ = view_data
    filtered = filter_players(players, ["2", "3"], ["AAA"], ["Clay"], (25, 50))
    assert filtered["player_id"].tolist() == ["2"]
    assert filter_players(players, [], [], [], (1, 100)).empty


def test_nationalities_use_verified_database_totals_or_filtered_players(view_data):
    players, nationalities = view_data
    breakdown, disagrees = nationality_breakdown(players, nationalities, player_subset=False)
    assert breakdown is nationalities
    assert not disagrees

    subset = filter_players(players, ["1"], [], SURFACES, (1, 100))
    breakdown, disagrees = nationality_breakdown(subset, nationalities, player_subset=True)
    assert breakdown["losses"].sum() == 2
    assert not disagrees


def test_nationality_counts_that_do_not_match_cohort_are_excluded(view_data):
    players, nationalities = view_data
    nationalities.loc[0, "wins"] += 1
    breakdown, disagrees = nationality_breakdown(players, nationalities, player_subset=False)
    assert disagrees
    assert breakdown["wins"].sum() == 10


@pytest.mark.parametrize("field, value", [(3, 101), (4, "Hard"), (5, -1), (6, 0.5)])
def test_normalization_rejects_invalid_inputs(player_rows, field, value):
    row = list(player_rows[0])
    row[field] = value
    with pytest.raises(DataContractError):
        normalize([row], PLAYER_COLUMNS, player=True)


def test_normalization_rejects_duplicate_grain(player_rows):
    with pytest.raises(DataContractError):
        normalize([player_rows[0], player_rows[0]], PLAYER_COLUMNS, player=True)
