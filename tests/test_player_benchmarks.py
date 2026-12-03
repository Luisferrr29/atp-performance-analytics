import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from analytics import SURFACES, filter_players, normalize, player_surface_results
from conftest import PLAYER_COLUMNS

ROWS = [
    (1, "Fixture Player", "ESP", 4, "Clay", 8, 2),
    (1, "Fixture Player", "ESP", 4, "Grass", 4, 0),
    (2, "Fixture Player", "ESP", 8, "Clay", 2, 4),
    (2, "Fixture Player", "ESP", 8, "Grass", 0, 0),
    (3, "Fixture Player C", "USA", 12, "Clay", 3, 7),
    (4, "Fixture Player D", "ESP", 50, "Clay", 9, 1),
]


@pytest.fixture
def ranking_scope():
    players = normalize(ROWS, PLAYER_COLUMNS, player=True)
    return filter_players(players, [], [], SURFACES, (1, 15))


def test_leave_one_out_uses_each_focal_players_counts_independently(ranking_scope):
    before = ranking_scope.copy(deep=True)
    inclusive = player_surface_results(ranking_scope, ["1", "2"], ("Clay",)).set_index("player_id")
    adjusted = player_surface_results(
        ranking_scope, ["1", "2"], ("Clay",), leave_one_out=True,
    ).set_index("player_id")

    assert inclusive["country_outcomes"].tolist() == [16, 16]
    assert inclusive["country_players"].tolist() == [2, 2]
    assert inclusive["country_rate"].tolist() == pytest.approx([10 / 16, 10 / 16])
    assert adjusted["country_outcomes"].tolist() == [6, 10]
    assert adjusted["country_players"].tolist() == [1, 1]
    assert adjusted["country_rate"].tolist() == pytest.approx([2 / 6, 8 / 10])
    pd.testing.assert_series_equal(adjusted["win_rate"], inclusive["win_rate"])
    pd.testing.assert_series_equal(adjusted["cohort_rate"], inclusive["cohort_rate"])
    assert adjusted["cohort_outcomes"].tolist() == [26, 26]
    assert adjusted["cohort_rate"].tolist() == pytest.approx([13 / 26, 13 / 26])
    pd.testing.assert_frame_equal(ranking_scope, before)


def test_leave_one_out_reports_unavailable_benchmark_after_excluding_sole_player(ranking_scope):
    results = player_surface_results(
        ranking_scope, ["1", "2"], ("Grass", "Faster Hard"), leave_one_out=True,
    ).set_index(["player_id", "surface"])
    assert results.loc[("1", "Grass"), "country_outcomes"] == 0
    assert results.loc[("1", "Grass"), "country_players"] == 0
    assert pd.isna(results.loc[("1", "Grass"), "country_rate"])
    assert results.loc[("1", "Grass"), "cohort_rate"] == 1.0
    assert results.loc[("2", "Grass"), "country_rate"] == 1.0
    assert results.loc[("2", "Grass"), "country_players"] == 1
    unavailable = results.loc[("2", "Faster Hard")]
    assert unavailable["played"] == 0
    assert pd.isna(unavailable["win_rate"])
    assert pd.isna(unavailable["country_rate"])
    assert pd.isna(unavailable["cohort_rate"])


def test_player_lab_toggle_updates_benchmark_without_dropping_sparse_surfaces():
    app = AppTest.from_string(f"""
from analytics import normalize
from player_lab_ui import player_lab
player_lab(normalize({ROWS!r}, {PLAYER_COLUMNS!r}, player=True))
""").run()
    assert not app.exception
    initial = app.dataframe[0].value.set_index("Surface")
    assert initial.loc["Grass", "Country win %"] == "100.0%"
    assert initial.loc["Grass", "Sample"] == "Low sample"

    app.toggle(key="player_leave_one_out").set_value(True).run()
    assert not app.exception
    adjusted = app.dataframe[0].value.set_index("Surface")
    assert adjusted.loc["Grass", "Country win %"] == "N/A"
    assert adjusted.loc["Grass", "Country sample"] == "No outcomes"
    assert adjusted.loc["Grass", "Cohort win %"] == "100.0%"
    assert adjusted.loc["Grass", "Player win %"] == "100.0%"

    app.number_input(key="player_minimum").set_value(1).run()
    app.multiselect(key="player_selection").set_value(["1", "2"]).run()
    assert any("Fixture Player (#4)" in item.value for item in app.markdown)
    assert any("Fixture Player (#8)" in item.value for item in app.markdown)

    app.selectbox(key="player_chart_focus").set_value("2").run()
    assert not app.exception
    assert any("Fixture Player (#8)" in item.value for item in app.markdown)
    assert not any("Fixture Player (#4)" in item.value for item in app.markdown)


def test_player_lab_keeps_four_profiles_and_shows_weighted_peer_reference():
    app = AppTest.from_string(f"""
from analytics import normalize
from player_lab_ui import player_lab
player_lab(normalize({ROWS!r}, {PLAYER_COLUMNS!r}, player=True))
""").run()
    app.multiselect(key="player_selection").set_value(["1", "2", "3", "4"]).run()
    assert not app.exception
    assert len(app.dataframe[0].value) == 16
    chart = app.get("vega_lite_chart") or app.get("arrow_vega_lite_chart")
    assert len(chart) == 1
    profiles = next(item.proto.body for item in app.get("html") if 'class="pl-profiles"' in item.proto.body)
    assert profiles.count('class="pl-profile"') == 4

    app.toggle(key="player_leave_one_out").set_value(True).run()
    cards = next(item.proto.body for item in app.get("html") if 'class="pl-reference-grid"' in item.proto.body)
    assert "Peers only · In use" in cards
    assert "76.7%" in cards  # 23 wins from 30 country outcomes on the selected surfaces.
    assert "68.8%" in cards  # 11 wins from the 16 outcomes after excluding player #4.
