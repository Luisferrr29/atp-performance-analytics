"""Streamlit entry point for ATP Surface Intelligence."""

import os

import psycopg
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from analytics import DataContractError
from comparison_ui import comparison_lab
from country_dna_ui import country_dna
from database import load_views
from design import brand, navigation_labels
from discover_ui import discover, research_hero
from player_lab_ui import player_lab
from research_methods import methodology, research_lab
from research_ui import surface_atlas

st.set_page_config(
    page_title="ATP Surface Intelligence", page_icon="🎾",
    layout="wide", initial_sidebar_state="collapsed",
)

NAVIGATION = {
    "Discover": discover,
    "Surface Atlas": surface_atlas,
    "Country DNA": country_dna,
    "Player Lab": player_lab,
    "Surface Comparison Lab": comparison_lab,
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
    with st.container(key="product-nav"):
        navigation_labels()
        page = st.radio(
            "Dashboard page", NAVIGATION, horizontal=True,
            label_visibility="collapsed", key="navigation", width="stretch",
        )
    if page == "Discover":
        research_hero()

    is_methodology = page == "Methodology"
    refresh = not is_methodology and st.sidebar.button(
        "Refresh data", help="Query Supabase again before the five-minute cache expires.",
    )
    data = None
    try:
        dsn = database_url()
        if dsn:
            if refresh:
                cached_views.clear(dsn)
            with st.spinner("Loading Supabase results…"):
                data = cached_views(dsn)
        elif not is_methodology:
            st.info("Set ATP_DATABASE_URL in Streamlit secrets or the server environment to load live results.")
    except DataContractError as error:
        if not is_methodology:
            st.error(str(error))
    except psycopg.Error:
        if not is_methodology:
            st.error("Supabase results are unavailable. Check the connection settings and read-only access to both views, then refresh.")

    if is_methodology:
        methodology(*(data or ()))
        return
    if data is None:
        return
    players, nationalities = data
    if players.empty:
        st.info("The player performance view returned no results.")
        return

    if page in ("Discover", "Surface Atlas", "Country DNA"):
        NAVIGATION[page](players, nationalities)
    else:
        NAVIGATION[page](players)


if __name__ == "__main__":
    main()
