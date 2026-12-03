"""Shared controls used by the research pages."""

import streamlit as st

from research_ui import MIN_OUTCOMES, MIN_PLAYERS


def sample_inputs(key):
    players, outcomes = st.columns(2)
    return (
        players.number_input("Minimum active players", min_value=1, value=MIN_PLAYERS, key=f"{key}_players"),
        outcomes.number_input("Minimum outcomes", min_value=1, value=MIN_OUTCOMES, key=f"{key}_outcomes"),
    )
