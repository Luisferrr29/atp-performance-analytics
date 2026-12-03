import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from analytics import SURFACES, normalize
from conftest import PLAYER_COLUMNS
from star_impact import exclude_player, star_player_impact


@pytest.fixture
def impact_rows():
    return normalize(
        [
            ("1", "A One", "AAA", 1, "Clay", 12, 3),
            ("1", "A One", "AAA", 1, "Grass", 4, 6),
            ("2", "A Two", "AAA", 2, "Clay", 2, 8),
            ("2", "A Two", "AAA", 2, "Grass", 9, 1),
            ("2", "A Two", "AAA", 2, "Faster Hard", 0, 0),
            ("3", "B One", "BBB", 3, "Clay", 8, 2),
        ],
        PLAYER_COLUMNS,
        player=True,
    )


def test_exclusion_is_scoped_to_the_country_and_leaves_input_intact(impact_rows):
    original = impact_rows.copy(deep=True)
    adjusted = exclude_player(impact_rows, "AAA", "1")
    assert set(adjusted["player_id"]) == {"2", "3"}
    pd.testing.assert_frame_equal(exclude_player(impact_rows, "BBB", "1"), original)
    pd.testing.assert_frame_equal(exclude_player(impact_rows, "AAA", None), original)
    pd.testing.assert_frame_equal(impact_rows, original)


def test_star_impact_recomputes_weighted_outcomes_and_share(impact_rows):
    overall, by_surface = star_player_impact(
        impact_rows, "AAA", "1", min_players=1, min_outcomes=1,
    )

    assert overall["before_active_players"] == 2
    assert overall["after_active_players"] == 1
    assert overall["before_played"] == 45
    assert overall["after_played"] == 20
    assert overall["before_win_rate"] == pytest.approx(27 / 45)
    assert overall["after_win_rate"] == pytest.approx(11 / 20)
    assert overall["change_pp"] == pytest.approx(-5)
    assert overall["player_wins"] == 16
    assert overall["win_share"] == pytest.approx(16 / 27)

    assert tuple(by_surface["surface"]) == SURFACES
    clay, grass, faster_hard, slower_hard = [row for _, row in by_surface.iterrows()]
    assert clay["before_played"] == 25
    assert clay["after_played"] == 10
    assert clay["before_win_rate"] == pytest.approx(14 / 25)
    assert clay["after_win_rate"] == pytest.approx(2 / 10)
    assert clay["change_pp"] == pytest.approx(-36)
    assert grass["change_pp"] == pytest.approx(25)
    assert pd.isna(faster_hard["before_win_rate"])
    assert pd.isna(slower_hard["after_win_rate"])
    assert pd.isna(slower_hard["win_share"])


@pytest.mark.parametrize(("min_players", "min_outcomes"), [(2, 1), (1, 21)])
def test_adjusted_rates_require_both_minimums_but_retain_counts(impact_rows, min_players, min_outcomes):
    overall, _ = star_player_impact(
        impact_rows, "AAA", "1", min_players=min_players, min_outcomes=min_outcomes,
    )
    assert overall["before_sample"] == "Meets minimum"
    assert overall["after_sample"] == "Low sample"
    assert overall["after_active_players"] == 1
    assert overall["after_played"] == 20
    assert pd.isna(overall["after_win_rate"])
    assert pd.isna(overall["change_pp"])
    assert overall["win_share"] == pytest.approx(16 / 27)


def test_single_surface_and_empty_remaining_group_show_na(impact_rows):
    single, surfaces = star_player_impact(
        impact_rows, "BBB", "3", min_players=1, min_outcomes=1, surfaces=("Clay",),
    )
    assert surfaces["surface"].tolist() == ["Clay"]
    assert single["before_win_rate"] == pytest.approx(.8)
    assert single["after_active_players"] == 0
    assert single["after_played"] == 0
    assert single["win_share"] == pytest.approx(1)
    assert pd.isna(single["after_win_rate"])
    assert pd.isna(single["change_pp"])

    empty, rows = star_player_impact(impact_rows, "CCC", "3", min_players=1, min_outcomes=1)
    assert empty["before_sample"] == empty["after_sample"] == "No outcomes"
    assert pd.isna(empty["win_share"])
    assert rows["after_played"].tolist() == [0, 0, 0, 0]


def _render_country_dna(players):
    from analytics import summarize
    from country_dna_ui import country_dna

    country_dna(players, summarize(players, ["country", "surface"]))


def test_country_dna_exclusion_controls_update_all_four_surfaces(impact_rows):
    app = AppTest.from_function(_render_country_dna, args=(impact_rows,)).run()
    assert not app.exception
    assert len(app.get("vega_lite_chart") or app.get("arrow_vega_lite_chart")) == 2
    assert app.selectbox(key="dna_star_player").value == "1"
    assert app.dataframe[1].value.loc[0, "Without player"] == "N/A"

    app.number_input(key="dna_players").set_value(1).run()
    assert not app.exception
    assert app.dataframe[1].value.loc[0, "Without player"] == "20.0%"
    assert app.dataframe[1].value.loc[0, "Change"] == "-36.0 pp"
    assert app.dataframe[1].value.loc[0, "Remaining players"] == 1

    app.selectbox(key="dna_star_player").set_value("2").run()
    assert not app.exception
    assert app.dataframe[1].value.loc[0, "Without player"] == "80.0%"
    assert app.dataframe[1].value.loc[0, "Change"] == "+24.0 pp"

    app.selectbox(key="dna_country").set_value("BBB").run()
    assert not app.exception
    assert app.selectbox(key="dna_star_player").value == "3"
    assert app.dataframe[1].value.loc[0, "Without player"] == "N/A"
