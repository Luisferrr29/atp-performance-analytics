from pathlib import Path

import psycopg
import streamlit as st
from streamlit.testing.v1 import AppTest

import database
from analytics import normalize
from conftest import PLAYER_COLUMNS

APP = Path(__file__).resolve().parents[1] / "app.py"


def chart_count(app):
    return len(app.get("vega_lite_chart") or app.get("arrow_vega_lite_chart"))


def test_missing_configuration_still_allows_methodology(monkeypatch):
    monkeypatch.delenv("ATP_DATABASE_URL", raising=False)
    monkeypatch.setattr(st, "secrets", {})
    app = AppTest.from_file(str(APP)).run()
    assert not app.exception
    assert "Set ATP_DATABASE_URL" in app.info[0].value

    app.radio[0].set_value("Methodology").run()
    assert not app.exception
    assert app.header[0].value == "Methodology and data sources"


def test_secrets_file_configuration(monkeypatch, view_data):
    monkeypatch.delenv("ATP_DATABASE_URL", raising=False)
    monkeypatch.setattr(database, "load_views", lambda _: view_data)
    app = AppTest.from_file(str(APP))
    app.secrets["ATP_DATABASE_URL"] = "fixture-streamlit-secret"
    app.run()
    assert not app.exception
    assert app.metric[3].value == "15"


def test_filters_and_pages(monkeypatch, view_data):
    monkeypatch.setenv("ATP_DATABASE_URL", "fixture-dashboard")
    monkeypatch.setattr(database, "load_views", lambda _: view_data)
    app = AppTest.from_file(str(APP)).run()
    assert not app.exception
    assert [item.value for item in app.metric] == ["3", "2", "12", "15"]
    assert chart_count(app) == 1
    assert app.radio(key="navigation").options == [
        "Discover", "Surface Atlas", "Country DNA", "Player Lab",
        "Surface Comparison Lab", "Research Lab", "Methodology",
    ]

    app.sidebar.button[0].click().run()
    assert not app.exception
    app.radio(key="navigation").set_value("Country DNA").run()
    assert not app.exception
    evidence = app.dataframe[0].value
    assert list(evidence["Surface"]) == ["Clay", "Grass", "Faster Hard", "Slower Hard"]
    assert evidence["Outcomes"].sum() == 11
    assert evidence["Wins"].sum() == 8

    app.radio(key="navigation").set_value("Player Lab").run()
    assert not app.exception
    assert chart_count(app) == 1
    assert app.multiselect(key="player_selection").value == ["1"]
    assert set(app.dataframe[0].value["Sample"]) == {"No outcomes", "Meets minimum"}
    app.multiselect(key="player_selection").set_value(["2", "3"]).run()
    assert not app.exception
    assert set(app.dataframe[0].value["Player"]) == {"Fixture Player B", "Fixture Player C"}

    app.multiselect(key="player_surfaces").set_value([]).run()
    assert not app.exception
    assert "No players or surfaces" in app.info[0].value


def test_connection_errors_do_not_expose_driver_details(monkeypatch):
    monkeypatch.setenv("ATP_DATABASE_URL", "fixture-unavailable")

    def unavailable(_):
        raise psycopg.OperationalError("sensitive-driver-detail")

    monkeypatch.setattr(database, "load_views", unavailable)
    app = AppTest.from_file(str(APP)).run()
    assert not app.exception
    assert "Supabase results are unavailable" in app.error[0].value
    assert "sensitive-driver-detail" not in app.error[0].value


def test_empty_views_show_an_explicit_message(monkeypatch, view_data):
    monkeypatch.setenv("ATP_DATABASE_URL", "fixture-empty")
    monkeypatch.setattr(database, "load_views", lambda _: tuple(frame.iloc[:0] for frame in view_data))
    app = AppTest.from_file(str(APP)).run()
    assert not app.exception
    assert "returned no results" in app.info[0].value


def test_atlas_filters_metrics_and_empty_states(monkeypatch, view_data):
    monkeypatch.setenv("ATP_DATABASE_URL", "fixture-atlas")
    monkeypatch.setattr(database, "load_views", lambda _: view_data)
    app = AppTest.from_file(str(APP)).run()
    assert "The Story Behind the Numbers" in [item.value for item in app.header]

    app.radio(key="navigation").set_value("Surface Atlas").run()
    assert not app.exception
    assert set(app.dataframe[0].value["Country"]) == {"AAA"}
    app.checkbox(key="atlas_show_all").check().run()
    assert set(app.dataframe[0].value["Sample"]) == {"Meets minimum", "Low sample", "No outcomes"}
    assert "N/A" in app.dataframe[0].value["Win %"].tolist()

    app.multiselect(key="atlas_countries").set_value(["AAA"]).run()
    app.radio(key="atlas_mode").set_value("Surface advantage").run()
    assert chart_count(app) == 1
    assert set(app.dataframe[0].value["Country"]) == {"AAA"}
    assert app.dataframe[0].value.loc[0, "Cohort outcomes"] == 11

    app.radio(key="atlas_mode").set_value("Player outcomes").run()
    app.checkbox(key="atlas_show_all").uncheck().run()
    app.number_input(key="atlas_min_outcomes").set_value(12).run()
    assert not app.dataframe
    assert "No selected country meets both" in app.info[0].value
    app.checkbox(key="atlas_show_all").check().run()
    assert "Meets minimum" not in app.dataframe[0].value["Sample"].tolist()
    app.slider(key="atlas_ranks").set_value((21, 50)).run()
    assert app.dataframe[0].value.loc[0, "Cohort outcomes"] == 1

    app.multiselect(key="atlas_surfaces").set_value([]).run()
    assert not app.exception
    assert "No countries or surfaces" in app.info[0].value


def test_matchup_sample_threshold_controls_observed_gap(monkeypatch, view_data, player_rows):
    players = normalize([*player_rows, (3, "Fixture Player C", "BBB", 52, "Clay", 2, 6)], PLAYER_COLUMNS, player=True)
    monkeypatch.setenv("ATP_DATABASE_URL", "fixture-matchup")
    monkeypatch.setattr(database, "load_views", lambda _: (players, view_data[1]))
    app = AppTest.from_file(str(APP)).run()
    app.radio(key="navigation").set_value("Surface Comparison Lab").run()
    assert not app.exception
    assert not app.metric
    assert "Both groups must meet" in app.info[0].value
    app.number_input(key="matchup_players").set_value(1).run()
    app.number_input(key="matchup_outcomes").set_value(8).run()
    assert not app.exception
    assert app.metric[0].value == "+47.7 pp"
    assert chart_count(app) == 1
    assert app.dataframe[0].value["Outcomes"].tolist() == [11, 8]

    app.selectbox(key="comparison_excluded").set_value("2").run()
    assert not app.exception
    assert app.metric[1].value == "+55.0 pp"
    assert app.dataframe[1].value["Outcomes"].tolist() == [10, 8]

    app.slider(key="matchup_ranks").set_value((1, 20)).run()
    assert not app.exception
    assert "No outcomes" in app.dataframe[0].value["Sample"].tolist()


def test_research_lab_inspects_rank_bands_and_empty_subsets(monkeypatch, view_data):
    monkeypatch.setenv("ATP_DATABASE_URL", "fixture-rank-lab")
    monkeypatch.setattr(database, "load_views", lambda _: view_data)
    app = AppTest.from_file(str(APP)).run()
    app.radio(key="navigation").set_value("Research Lab").run()
    assert not app.exception
    assert len(app.dataframe[0].value) == 3
    assert "At least two rank bands" in app.info[0].value
    app.number_input(key="research_players").set_value(1).run()
    app.number_input(key="research_outcomes").set_value(1).run()
    assert chart_count(app) == 1
    assert app.dataframe[1].value.loc[0, "Player"] == "Fixture Player A"

    app.selectbox(key="research_band").set_value("Ranks 51–100").run()
    assert not app.exception
    assert "No player records" in app.info[0].value
