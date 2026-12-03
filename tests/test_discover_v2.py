import pytest
from streamlit.testing.v1 import AppTest

from analytics import country_surface_results, mark_samples, normalize
from conftest import PLAYER_COLUMNS
from discover_ui import featured_star, notable_findings


@pytest.fixture
def study_players():
    return normalize([
        (1, "Fixture Player A", "ESP", 1, "Clay", 30, 0),
        (2, "Fixture Player B", "ESP", 2, "Clay", 2, 8),
        (3, "Fixture Player C", "ESP", 3, "Clay", 8, 2),
        (4, "Fixture Player D", "ESP", 4, "Clay", 5, 5),
        (5, "Fixture Player E", "ITA", 5, "Clay", 3, 7),
        (6, "Fixture Player F", "ITA", 6, "Clay", 3, 7),
        (7, "Fixture Player G", "ITA", 7, "Clay", 3, 7),
        (2, "Fixture Player B", "ESP", 2, "Grass", 2, 8),
        (3, "Fixture Player C", "ESP", 3, "Grass", 2, 8),
        (4, "Fixture Player D", "ESP", 4, "Grass", 2, 8),
        (5, "Fixture Player E", "ITA", 5, "Grass", 8, 2),
        (6, "Fixture Player F", "ITA", 6, "Grass", 8, 2),
        (7, "Fixture Player G", "ITA", 7, "Grass", 8, 2),
        (8, "Fixture Player H", "SRB", 8, "Clay", 25, 0),
        (9, "Fixture Player I", "USA", 9, "Clay", 0, 0),
    ], PLAYER_COLUMNS, player=True)


def test_four_findings_include_both_directions_and_only_qualifying_groups(study_players):
    data, _ = country_surface_results(study_players)
    findings = notable_findings(mark_samples(data, min_players=3, min_outcomes=30))
    assert {(row["country"], row["surface"]) for row in findings} == {
        ("ESP", "Clay"), ("ITA", "Clay"), ("ESP", "Grass"), ("ITA", "Grass"),
    }
    assert findings[0]["advantage_pp"] > 0 > findings[1]["advantage_pp"]


def test_featured_star_uses_weighted_rates_and_respects_remaining_sample(study_players):
    player, summary = featured_star(study_players, min_players=3, min_outcomes=30)
    assert player["player_id"] == "1"
    assert summary["before_win_rate"] == pytest.approx(51 / 90)
    assert summary["after_win_rate"] == pytest.approx(21 / 60)
    assert summary["change_pp"] == pytest.approx((21 / 60 - 51 / 90) * 100)
    assert summary["win_share"] == pytest.approx(30 / 51)
    assert featured_star(study_players, min_players=4, min_outcomes=30) is None
    assert featured_star(study_players, min_players=3, min_outcomes=81) is None


def test_country_dna_button_carries_the_featured_country_and_player():
    app = AppTest.from_string("""
from analytics import normalize
from discover_ui import discover, research_hero
import streamlit as st

page = st.radio("Dashboard page", ["Discover", "Country DNA"], key="navigation")
if page == "Discover":
    research_hero()
    players = normalize([
        (1, "Fixture Player A", "ESP", 1, "Clay", 30, 0),
        (2, "Fixture Player B", "ESP", 2, "Clay", 2, 8),
        (3, "Fixture Player C", "ESP", 3, "Clay", 8, 2),
        (4, "Fixture Player D", "ESP", 4, "Clay", 5, 5),
    ], ("player_id", "player", "country", "rank", "surface", "wins", "losses"), player=True)
    discover(players, None)
else:
    st.selectbox("Country", ["ITA", "ESP"], key="dna_country")
    st.selectbox("Player", ["3", "1"], key="dna_star_player")
""").run()
    assert not app.exception
    assert [item.value for item in app.metric] == ["4", "1", "12", "60"]
    assert "What Does the Evidence Actually Suggest?" in [item.value for item in app.header]

    app.button(key="discover_country_dna").click().run()
    assert not app.exception
    assert app.radio(key="navigation").value == "Country DNA"
    assert app.selectbox(key="dna_country").value == "ESP"
    assert app.selectbox(key="dna_star_player").value == "1"
