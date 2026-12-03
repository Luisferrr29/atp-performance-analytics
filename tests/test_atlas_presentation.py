import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from analytics import SURFACES, country_surface_results, mark_samples, normalize
from conftest import PLAYER_COLUMNS
from research_ui import ATLAS_MODES, atlas_standouts, gap_text, surface_matrix


@pytest.mark.parametrize("mode", ATLAS_MODES)
def test_heatmap_retains_samples_and_hover_details_in_each_mode(monkeypatch, view_data, mode):
    players, _ = view_data
    groups, _ = country_surface_results(players)
    annotated = mark_samples(groups, min_players=2, min_outcomes=10)
    captured = {}

    def capture_chart(chart, **kwargs):
        captured.update(chart.to_dict())

    monkeypatch.setattr(st, "altair_chart", capture_chart)
    surface_matrix(annotated, mode, SURFACES)
    cells = next(iter(captured["datasets"].values()))
    assert {(cell["country"], cell["surface"]) for cell in cells} == {
        (country, surface) for country in ("AAA", "BBB") for surface in SURFACES
    }
    sparse = next(cell for cell in cells if cell["sample"] == "Low sample")
    missing = next(cell for cell in cells if cell["sample"] == "No outcomes")
    assert sparse["cell"] == ("4*" if mode == "Player outcomes" else "Low")
    assert missing["cell"] == "—"

    hover = captured["params"][0]["select"]
    assert hover["fields"] == ["country", "surface"]
    assert hover["on"] == "pointerover"
    assert {
        "nationality", "active_players", "played", "record_label", "win_label", "cohort_label", "sample",
    } <= {field["field"] for field in captured["layer"][-1]["encoding"]["tooltip"]}
    if mode == "Surface advantage":
        color = captured["layer"][2]["encoding"]["color"]
        assert color["scale"]["domainMid"] == 0
        low, high = color["scale"]["domain"]
        assert low == -high
        assert 0 in color["legend"]["values"]


def test_standout_cards_use_eligible_extrema_and_show_sample_sizes(monkeypatch):
    players = normalize([
        (1, "Fixture A", "ESP", 1, "Clay", 18, 2),
        (2, "Fixture B", "ESP", 2, "Clay", 16, 4),
        (3, "Fixture C", "FRA", 3, "Clay", 5, 15),
        (4, "Fixture D", "FRA", 4, "Clay", 7, 13),
        (5, "Fixture E", "USA", 5, "Clay", 40, 0),
    ], PLAYER_COLUMNS, player=True)
    groups, _ = country_surface_results(players)
    annotated = mark_samples(groups, min_players=2, min_outcomes=30)
    rendered = []

    monkeypatch.setattr(st, "subheader", lambda *args: None)
    monkeypatch.setattr(st, "caption", lambda *args: None)
    monkeypatch.setattr(st, "html", rendered.append)
    atlas_standouts(annotated)

    assert len(rendered) == 1
    assert "Spain (ESP)" in rendered[0] and "France (FRA)" in rendered[0]
    assert "United States" not in rendered[0]
    assert rendered[0].count("2 active players · 40 outcomes") == 2
    assert "85.0%" in rendered[0] and "71.7%" in rendered[0]


def test_country_focus_shows_all_surfaces_and_preserves_the_rank_scope_benchmark():
    app = AppTest.from_string("""
from analytics import normalize, summarize
from research_ui import surface_atlas

players = normalize([
    (1, "Fixture A", "ESP", 1, "Clay", 18, 2),
    (2, "Fixture B", "ESP", 2, "Clay", 16, 4),
    (1, "Fixture A", "ESP", 1, "Grass", 3, 2),
    (3, "Fixture C", "FRA", 3, "Clay", 5, 15),
    (4, "Fixture D", "FRA", 4, "Clay", 7, 13),
], ("player_id", "player", "country", "rank", "surface", "wins", "losses"), player=True)
surface_atlas(players, summarize(players, ["country", "surface"]))
""").run()
    app.multiselect(key="atlas_countries").set_value(["ESP"])
    app.multiselect(key="atlas_surfaces").set_value(["Clay"]).run()
    app.selectbox(key="atlas_focus_country").set_value("ESP").run()

    def profile():
        return next(
            node.proto.body for node in app.get("html") if '<section class="atlas-profile"' in node.proto.body
        )

    assert not app.exception
    assert "Spain (ESP)" in profile()
    assert all(f"<h4>{surface}</h4>" in profile() for surface in SURFACES)
    assert "All four surfaces" in profile()
    assert "Cohort 57.5%" in profile()
    assert "Low sample" in profile()
    assert "No outcomes" in profile()

    app.radio(key="atlas_mode").set_value("Surface advantage").run()
    assert "+27.5 pp" in profile()
    app.radio(key="atlas_mode").set_value("Player outcomes").run()
    assert "<strong>40</strong>" in profile()

    app.multiselect(key="atlas_countries").set_value(["FRA"]).run()
    assert not app.exception
    assert app.selectbox(key="atlas_focus_country").value is None


@pytest.mark.parametrize("value", [0, -0.00001, 0.00001])
def test_gap_text_displays_rounded_zero_without_a_direction(value):
    assert gap_text(value) == "0.0 pp"
