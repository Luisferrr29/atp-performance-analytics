"""Streamlit entry point for ATP Surface Intelligence."""

import os

import psycopg
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from analytics import DataContractError
from database import load_views
from lab_ui import country_dna, matchup_lab, player_lab, research_lab
from research_ui import brand, discover, methodology, research_hero, surface_atlas

st.set_page_config(
    page_title="ATP Surface Intelligence", page_icon="🎾",
    layout="wide", initial_sidebar_state="collapsed",
)

NAVIGATION = {
    "Discover": discover,
    "Surface Atlas": surface_atlas,
    "Country DNA": country_dna,
    "Player Lab": player_lab,
    "Surface Matchup Lab": matchup_lab,
    "Research Lab": research_lab,
    "Methodology": methodology,
}


@st.cache_data(ttl=300, max_entries=4, show_spinner=False)
def cached_views(dsn):
    return load_views(dsn)


def database_url():
    if url := os.getenv("ATP_DATABASE_URL", "").strip():
        return url
    try:
        url = st.secrets.get("ATP_DATABASE_URL")
    except StreamlitSecretNotFoundError:
        return None
    except (ValueError, OSError):
        raise DataContractError("Check the syntax and permissions of the Streamlit secrets file.") from None
    if url is not None and not isinstance(url, str):
        raise DataContractError("ATP_DATABASE_URL must be a quoted PostgreSQL connection string.")
    return url.strip() if url else None


def main():
    brand()
    page = st.radio("Dashboard page", NAVIGATION, horizontal=True, label_visibility="collapsed", key="navigation", width="stretch")
    if page == "Discover":
        research_hero()
    if page == "Methodology":
        methodology()
        return

    refresh = st.sidebar.button("Refresh data", help="Query Supabase again before the five-minute cache expires.")
    try:
        dsn = database_url()
        if not dsn:
            st.info("Set ATP_DATABASE_URL in Streamlit secrets or the server environment to load live results.")
            return
        if refresh:
            cached_views.clear(dsn)
        with st.spinner("Loading Supabase results…"):
            players, nationalities = cached_views(dsn)
    except DataContractError as error:
        st.error(str(error))
        return
    except psycopg.Error:
        st.error("Supabase results are unavailable. Check the connection settings and read-only access to both views, then refresh.")
        return

    if players.empty:
        st.info("The player performance view returned no results.")
        return

    if page in ("Discover", "Surface Atlas", "Country DNA"):
        NAVIGATION[page](players, nationalities)
    else:
        NAVIGATION[page](players)


if __name__ == "__main__":
    main()
