import pandas as pd
import pytest

from analytics import country_comparison, normalize
from comparison_ui import compare_excluding_player
from country_names import country_label, country_name
from conftest import PLAYER_COLUMNS


def test_source_codes_keep_a_readable_name_and_original_key():
    assert country_label("SUI") == "Switzerland (SUI)"
    assert country_name("CHE") == country_name("SUI")
    assert country_label("ESP") == "Spain (ESP)"
    assert country_label("XXX") == "XXX"


def test_exclusion_changes_one_country_without_reweighting_the_cohort_or_other_country():
    rows = [
        (1, "A", "ESP", 1, "Clay", 9, 1),
        (2, "B", "ESP", 2, "Clay", 0, 10),
        (3, "C", "ITA", 3, "Clay", 5, 5),
        (4, "D", "ITA", 4, "Clay", 5, 5),
        (5, "E", "USA", 5, "Clay", 8, 2),
        (1, "A", "ESP", 1, "Grass", 30, 0),
    ]
    players = normalize(rows, PLAYER_COLUMNS, player=True)
    original_frame = players.copy(deep=True)
    minimums = {"min_players": 1, "min_outcomes": 10}
    original, original_gap = country_comparison(players, "ESP", "ITA", "Clay", **minimums)
    adjusted, adjusted_gap = compare_excluding_player(players, "ESP", "ITA", "Clay", "ESP", "1", **minimums)

    assert original_gap == pytest.approx(-5)
    assert adjusted_gap == pytest.approx(-50)
    assert adjusted["cohort_rate"].tolist() == pytest.approx([.54, .54])
    assert adjusted["cohort_outcomes"].tolist() == [50, 50]
    assert adjusted["advantage_pp"].tolist() == pytest.approx([-54, -4])
    assert adjusted["played"].tolist() == [10, 20]
    pd.testing.assert_series_equal(original.iloc[1], adjusted.iloc[1])
    pd.testing.assert_frame_equal(players, original_frame)


def test_exclusion_can_leave_zero_outcomes_without_an_adjusted_gap(view_data):
    players, _ = view_data
    adjusted, gap = compare_excluding_player(
        players, "AAA", "BBB", "Faster Hard", "BBB", "3",
        min_players=1, min_outcomes=1,
    )
    assert gap is None
    assert adjusted["played"].tolist() == [0, 0]
    assert adjusted["sample"].tolist() == ["No outcomes", "No outcomes"]
    assert adjusted["cohort_outcomes"].tolist() == [4, 4]
    assert adjusted["cohort_rate"].tolist() == [.5, .5]
    assert adjusted["win_rate"].isna().all()
