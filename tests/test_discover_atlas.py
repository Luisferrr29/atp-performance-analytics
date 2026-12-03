import pytest
from streamlit.testing.v1 import AppTest

from analytics import country_surface_results, mark_samples, normalize
from conftest import PLAYER_COLUMNS
from research_ui import atlas_countries, atlas_leaders, findings_conclusion


@pytest.fixture
def surface_groups():
    rows = [
        (1, "Player 1", "AAA", 1, "Clay", 8, 2),
        (2, "Player 2", "AAA", 2, "Clay", 8, 2),
        (1, "Player 1", "AAA", 1, "Grass", 2, 8),
        (2, "Player 2", "AAA", 2, "Grass", 2, 8),
        (3, "Player 3", "BBB", 3, "Clay", 2, 8),
        (4, "Player 4", "BBB", 4, "Clay", 2, 8),
        (3, "Player 3", "BBB", 3, "Grass", 8, 2),
        (4, "Player 4", "BBB", 4, "Grass", 8, 2),
        (5, "Player 5", "CCC", 5, "Grass", 39, 1),
    ]
    players = normalize(rows, PLAYER_COLUMNS, player=True)
    groups, _ = country_surface_results(players)
    return mark_samples(groups, min_players=2, min_outcomes=20)


def test_atlas_retains_country_grid_for_eligible_countries(surface_groups):
    displayed = atlas_countries(surface_groups, show_all=False)
    assert set(displayed["country"]) == {"AAA", "BBB"}
    assert len(displayed) == 8
    assert "No outcomes" in displayed["sample"].tolist()

    all_countries = atlas_countries(surface_groups, show_all=True)
    assert set(all_countries["country"]) == {"AAA", "BBB", "CCC"}
    assert all_countries.loc[all_countries["surface"].eq("Grass"), "cohort_outcomes"].tolist() == [80] * 3
    assert atlas_countries(surface_groups.assign(sample="Low sample"), show_all=False).empty


def test_surface_leaders_exclude_high_win_rate_from_sparse_country(surface_groups):
    grass = atlas_leaders(surface_groups, "Grass")
    assert grass["country"].tolist() == ["BBB", "AAA"]
    assert grass.iloc[0]["win_rate"] == pytest.approx(0.8)
    assert atlas_leaders(surface_groups, "Faster Hard").empty


def test_findings_conclusion_summarizes_supported_direction_changes(surface_groups):
    conclusion = findings_conclusion(surface_groups)
    assert "4 country–surface groups met the minimums" in conclusion
    assert "For 2 countries, gaps went in opposite directions" in conclusion
    assert "do not support any" in findings_conclusion(surface_groups.assign(sample="Low sample"))


def test_discover_filter_defaults_and_rerun():
    app = AppTest.from_string("""
from analytics import normalize, summarize
from discover_ui import discover

players = normalize(
    [(1, "Player 1", "AAA", 1, "Clay", 8, 2), (2, "Player 2", "BBB", 2, "Clay", 2, 8)],
    ("player_id", "player", "country", "rank", "surface", "wins", "losses"),
    player=True,
)
discover(players, summarize(players, ["country", "surface"]))
""").run()
    assert not app.exception
    assert app.number_input(key="discover_min_players").value == 3
    assert app.number_input(key="discover_min_outcomes").value == 30
    assert "What Does the Evidence Actually Suggest?" in [item.value for item in app.header]
    assert "No finding qualifies" in app.info[0].value

    app.number_input(key="discover_min_players").set_value(1)
    app.number_input(key="discover_min_outcomes").set_value(10).run()
    assert not app.exception
    assert not app.info
    html = "".join(item.proto.body for item in app.get("html"))
    assert "2 country–surface groups" in html
    assert html.count("Below Discover’s default minimums") == 2
    assert html.count("across 20 outcomes") == 2
