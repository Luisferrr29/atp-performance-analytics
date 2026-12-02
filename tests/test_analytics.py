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


def test_country_surface_advantage_uses_weighted_same_surface_cohort(view_data, player_rows):
    from analytics import country_surface_results

    players, _ = view_data
    extra = (4, "Fixture Player D", "BBB", 53, "Clay", 1, 8)
    players = normalize([*player_rows, extra], PLAYER_COLUMNS, player=True)
    results, mismatch = country_surface_results(players)
    clay = results.set_index(["country", "surface"]).loc["AAA", "Clay"]
    assert not mismatch
    assert clay["active_players"] == 2
    assert clay["played"] == 11
    assert clay["cohort_outcomes"] == 20
    assert clay["cohort_rate"] == pytest.approx(9 / 20)
    assert clay["advantage_pp"] == pytest.approx((8 / 11 - 9 / 20) * 100)
    empty = results.set_index(["country", "surface"]).loc["BBB", "Grass"]
    assert empty["active_players"] == 0
    assert pd.isna(empty["win_rate"])
    assert pd.isna(empty["advantage_pp"])


def test_atlas_benchmarks_follow_rank_range_and_handle_no_surfaces(view_data):
    from analytics import country_surface_results

    players, _ = view_data
    scoped = filter_players(players, [], [], SURFACES, (21, 50))
    results, _ = country_surface_results(scoped, surfaces=("Clay",))
    assert results["country"].tolist() == ["AAA"]
    assert results["cohort_outcomes"].tolist() == [1]
    assert results["advantage_pp"].tolist() == [0.0]
    assert country_surface_results(scoped, surfaces=())[0].empty
    assert country_surface_results(scoped.iloc[:0])[0].empty


def test_findings_exclude_sparse_examples_and_flat_differences():
    from analytics import country_surface_results, mark_samples, surface_findings

    rows = [
        (1, "A", "AAA", 1, "Clay", 3, 2),
        (2, "B", "AAA", 2, "Clay", 4, 1),
        (3, "C", "BBB", 3, "Clay", 1, 4),
        (4, "D", "BBB", 4, "Clay", 2, 3),
        (5, "E", "CCC", 5, "Clay", 20, 0),
    ]
    grid, _ = country_surface_results(normalize(rows, PLAYER_COLUMNS, player=True))
    data = mark_samples(grid, min_players=2, min_outcomes=10)
    assert set(data.loc[data["country"] == "CCC", "sample"]) == {"No outcomes", "Low sample"}
    leaders = surface_findings(data)
    assert [row["country"] for row in leaders] == ["BBB"]
    assert leaders[0]["advantage_pp"] == pytest.approx(-45.0)
    assert surface_findings(data.assign(advantage_pp=0)) == []
