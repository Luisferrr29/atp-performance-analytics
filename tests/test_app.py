from pathlib import Path

import psycopg
import streamlit as st
from streamlit.testing.v1 import AppTest

import database

APP = Path(__file__).resolve().parents[1] / "app.py"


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
    assert app.metric[3].value == "66.7%"


def test_filters_and_pages(monkeypatch, view_data):
    monkeypatch.setenv("ATP_DATABASE_URL", "fixture-dashboard")
    monkeypatch.setattr(database, "load_views", lambda _: view_data)
    app = AppTest.from_file(str(APP)).run()
    assert not app.exception
    assert [item.value for item in app.metric] == ["3", "15", "10", "66.7%"]
    assert len(app.get("vega_lite_chart")) == 1

    app.button[0].click().run()
    assert not app.exception
    app.radio[0].set_value("Players").run()
    assert len(app.dataframe[0].value) == 4

    app.radio[0].set_value("Nationalities").run()
    assert len(app.dataframe[0].value) == 2
    assert not app.warning

    app.radio[0].set_value("Compare").run()
    assert not app.exception
    assert len(app.get("vega_lite_chart")) == 1
    assert set(app.multiselect[0].value) == {"1", "2"}
    app.multiselect[0].set_value(["2", "3"]).run()
    assert set(app.dataframe[0].value["player"]) == {"Fixture Player B", "Fixture Player C"}

    app.sidebar.slider[0].set_value((50, 100)).run()
    assert not app.exception
    assert "at least two players" in app.info[0].value

    app.sidebar.multiselect[2].set_value(["Grass"]).run()
    assert "No player results" in app.info[0].value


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
