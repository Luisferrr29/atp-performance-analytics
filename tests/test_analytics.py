import pandas as pd
import pytest

from analytics import (
    SURFACES,
    DataContractError,
    country_comparison,
    country_surface_results,
    filter_players,
    mark_samples,
    nationality_breakdown,
    normalize,
    player_surface_results,
    rank_band_evidence,
    specialization_range,
    summarize,
    surface_findings,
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


def test_country_surface_advantage_uses_weighted_same_surface_cohort(player_rows):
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
    players, _ = view_data
    scoped = filter_players(players, [], [], SURFACES, (21, 50))
    results, _ = country_surface_results(scoped, surfaces=("Clay",))
    assert results["country"].tolist() == ["AAA"]
    assert results["cohort_outcomes"].tolist() == [1]
    assert results["advantage_pp"].tolist() == [0.0]
    assert country_surface_results(scoped, surfaces=())[0].empty
    assert country_surface_results(scoped.iloc[:0])[0].empty


def test_findings_exclude_sparse_examples_and_flat_differences():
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


def test_specialization_needs_two_surfaces_and_excludes_sparse_observations():
    surfaces = pd.DataFrame({
        "sample": ["Meets minimum", "Low sample", "Meets minimum", "No outcomes"],
        "advantage_pp": [15, 90, -10, float("nan")],
    })
    assert specialization_range(surfaces) == 25
    assert specialization_range(surfaces.iloc[:2]) is None


def test_player_results_keep_missing_surfaces_and_include_rank_scoped_benchmarks(view_data):
    players, _ = view_data
    results = player_surface_results(players, ["1"], ("Clay", "Slower Hard")).set_index("surface")
    assert results.loc["Clay", "country_rate"] == pytest.approx(8 / 11)
    assert results.loc["Clay", "cohort_outcomes"] == 11
    assert results.loc["Slower Hard", "played"] == 0
    assert pd.isna(results.loc["Slower Hard", "win_rate"])


def test_country_comparison_is_directional_and_suppresses_sparse_pairs(player_rows):
    players = normalize([*player_rows, (3, "Fixture Player C", "BBB", 52, "Clay", 2, 6)], PLAYER_COLUMNS, player=True)
    rows, gap = country_comparison(players, "AAA", "BBB", "Clay", min_players=1, min_outcomes=8)
    assert rows["played"].tolist() == [11, 8]
    assert rows["cohort_outcomes"].tolist() == [19, 19]
    assert gap == pytest.approx((8 / 11 - 2 / 8) * 100)

    rows, reversed_gap = country_comparison(players, "BBB", "AAA", "Clay", min_players=1, min_outcomes=8)
    assert reversed_gap == pytest.approx(-gap)
    rows, missing_gap = country_comparison(players, "AAA", "CCC", "Clay", min_players=1, min_outcomes=8)
    assert missing_gap is None
    assert rows["sample"].tolist() == ["Meets minimum", "No outcomes"]
    assert pd.isna(rows["win_rate"].iloc[1])

    rows, sparse_gap = country_comparison(players, "AAA", "BBB", "Clay", min_players=2, min_outcomes=8)
    assert sparse_gap is None
    assert rows["sample"].tolist() == ["Meets minimum", "Low sample"]


def test_rank_sensitivity_recomputes_both_rates_after_removing_each_player():
    rows = [
        (1, "A", "AAA", 1, "Clay", 3, 1),
        (2, "B", "AAA", 2, "Clay", 0, 4),
        (3, "C", "AAA", 3, "Clay", 5, 0),
        (4, "D", "BBB", 4, "Clay", 2, 5),
        (5, "E", "AAA", 40, "Clay", 2, 1),
    ]
    players = normalize(rows, PLAYER_COLUMNS, player=True)
    frame = rank_band_evidence(players, "AAA", "Clay", min_players=2, min_outcomes=8)
    top = frame.iloc[0]
    assert top["active_players"] == 3
    assert top["played"] == 13
    assert top["cohort_outcomes"] == 20
    assert top["advantage_pp"] == pytest.approx((8 / 13 - 10 / 20) * 100)
    assert top["sensitivity_low"] == pytest.approx((3 / 8 - 5 / 15) * 100)
    assert top["sensitivity_high"] == pytest.approx((8 / 9 - 10 / 16) * 100)
    assert frame["sample"].tolist() == ["Meets minimum", "Low sample", "No outcomes"]
    suppressed = rank_band_evidence(players, "AAA", "Clay", min_players=2, min_outcomes=9)
    assert pd.isna(suppressed["sensitivity_low"].iloc[0])
