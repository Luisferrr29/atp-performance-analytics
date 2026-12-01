"""Streamlit entry point for ATP Top 100 Performance Analysis (2025)."""

import os

import altair as alt
import pandas as pd
import psycopg
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from analytics import (
    SURFACES,
    DataContractError,
    filter_players,
    nationality_breakdown,
    summarize,
)
from database import load_views

st.set_page_config(page_title="ATP Top 100 Performance Analysis", page_icon="🎾", layout="wide")

STYLE = """
<style>
[data-testid="stMainBlockContainer"] { max-width: 1280px; padding-top: 3rem; }
[data-testid="stMetricValue"] { font-variant-numeric: tabular-nums; }
.hero {
    background: linear-gradient(115deg, #10213b 12%, #1e3b59 82%);
    border-radius: 1rem; color: #fff; padding: clamp(1.4rem, 4vw, 2.8rem);
    border-bottom: 4px solid #68d4b2; margin-bottom: .6rem;
}
.hero p { color: #d2e8ee; margin: 0; max-width: 42rem; font-size: 1rem; }
.hero .season { color: #8ee7cd; font-size: .76rem; letter-spacing: .15em; font-weight: 700; }
.hero h1 { color: #fff; font-size: clamp(2rem, 5vw, 3.4rem); line-height: 1.08;
           letter-spacing: -.045em; margin: .55rem 0 .85rem; padding: 0; }
</style>
<div class="hero">
  <p class="season">2025 ATP SEASON</p>
  <h1>ATP Top 100 Performance Analysis</h1>
  <p>Compare player and country results across court surfaces for the January 6, 2025 ATP Top 100.</p>
</div>
"""

ALL_RANKS = (1, 100)
NAVIGATION = ("Overview", "Players", "Nationalities", "Compare", "Methodology")
COLORS = ["#17695e", "#335c87", "#ae602b", "#76519e"]
RESULT_COLUMNS = {
    "player": st.column_config.TextColumn("Player"),
    "rank": st.column_config.NumberColumn("Jan 6 rank"),
    "country": st.column_config.TextColumn("Country"),
    "surface": st.column_config.TextColumn("Surface"),
    "played": st.column_config.NumberColumn("Played"),
    "wins": st.column_config.NumberColumn("Wins"),
    "losses": st.column_config.NumberColumn("Losses"),
    "win_rate": st.column_config.NumberColumn("Win %", format="percent"),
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


def methodology():
    st.header("Methodology and data sources")
    st.markdown(
        """
**Study scope.** The source dataset contains 1,076 match records from 12 ATP tournaments
and 214 tournament participants. The study population is the ATP Top 100 as of
January 6, 2025. Later ranking changes do not affect cohort membership. Matches
against opponents outside the Top 100 count toward a cohort player's record.

**Surface classification.** Clay, Grass, Faster Hard, and Slower Hard are the
categories stored in the database. Faster Hard and Slower Hard are project-defined
speed groups.

**Win percentage.** Wins ÷ (wins + losses), using the player view's competitive
outcomes with walkovers excluded. Combined rates sum wins and losses before dividing.
A row with zero played matches has no win percentage.

**Counting unit.** Results count each cohort player's match outcome. A match between
two cohort players contributes two player results. The dashboard's played count can
therefore differ from the dataset's count of distinct match records.

**Nationality.** Countries use the source view's country codes. For the full cohort,
the dashboard checks the nationality view's outcome totals against the player
view. If the totals differ, or if player or ranking filters are active, the dashboard
aggregates the filtered player outcomes by country and surface.

**Data sources.** Supabase PostgreSQL views
`public.atp_top100_surface_stats` and `public.atp_nationality_surface_stats`
supply the outcome data. The player view also supplies the January 6 baseline rank
and country for each player. Dashboard queries are cached for five minutes.
"""
    )


def rates_chart(frame, category, title, *, series=None, sort=None):
    played = frame.loc[frame["played"] > 0]
    if played.empty:
        st.info("No played matches in this selection.")
        return

    chart = alt.Chart(played).mark_bar(cornerRadiusEnd=4).encode(
        x=alt.X(f"{category}:N", title=None, sort=sort, axis=alt.Axis(labelAngle=0, labelLimit=165)),
        y=alt.Y("win_rate:Q", title="Win %", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%")),
        tooltip=[
            alt.Tooltip(f"{category}:N", title=title),
            alt.Tooltip("wins:Q", title="Wins"),
            alt.Tooltip("losses:Q", title="Losses"),
            alt.Tooltip("played:Q", title="Played"),
            alt.Tooltip("win_rate:Q", title="Win %", format=".1%"),
        ],
    )
    if series:
        highlighted = alt.selection_point(fields=[series], bind="legend")
        chart = chart.encode(
            xOffset=alt.XOffset(f"{series}:N"),
            color=alt.Color(f"{series}:N", title="Player", scale=alt.Scale(range=COLORS)),
            opacity=alt.condition(highlighted, alt.value(1), alt.value(0.25)),
            tooltip=[*chart.encoding.tooltip, alt.Tooltip(f"{series}:N", title="Player")],
        ).add_params(highlighted)
    else:
        chart = chart.encode(color=alt.value(COLORS[0]))

    st.altair_chart(chart.properties(height=305).configure_view(stroke=None), width="stretch")


def result_table(frame, fields):
    st.dataframe(
        frame.loc[:, fields],
        column_config={field: RESULT_COLUMNS[field] for field in fields},
        width="stretch",
        hide_index=True,
    )


def overview(frame):
    st.header("Cohort overview")
    wins, losses = int(frame["wins"].sum()), int(frame["losses"].sum())
    played = wins + losses
    metrics = st.columns(4)
    metrics[0].metric("Players with results", f"{frame.loc[frame['played'] > 0, 'player_id'].nunique():,}", border=True)
    metrics[1].metric("Player results", f"{played:,}", border=True)
    metrics[2].metric("Wins", f"{wins:,}", border=True)
    metrics[3].metric("Win percentage", f"{wins / played:.1%}" if played else "—", border=True)
    st.caption("Metrics reflect the filters. A match between two cohort players counts once for each player.")
    st.subheader("Win percentage by surface")
    rates_chart(summarize(frame, "surface"), "surface", "Surface", sort=list(SURFACES))
    st.caption("Study dataset · 1,076 match records · 12 ATP tournaments · 214 tournament participants")


def players_page(frame):
    st.header("Player performance by surface")
    st.caption("Rank refers to the January 6, 2025 ATP snapshot. Hard-court speed groups are project-defined.")
    if frame["player_id"].nunique() == 1:
        st.subheader(frame["player"].iloc[0])
        rates_chart(frame, "surface", "Surface", sort=list(SURFACES))
    fields = ["rank", "player", "country", "surface", "played", "wins", "losses", "win_rate"]
    result_table(frame.sort_values(["rank", "surface"]), fields)


def nationality_page(frame, nationalities, countries, surfaces, player_subset):
    st.header("Nationality performance")
    keep = nationalities["surface"].isin(surfaces)
    if countries:
        keep &= nationalities["country"].isin(countries)
    breakdown, disagrees = nationality_breakdown(
        frame, nationalities.loc[keep], player_subset=player_subset
    )
    if disagrees:
        st.warning("The nationality view totals differ from the player view. This page uses the cohort's player results.")
    elif player_subset:
        st.caption("Country results use the selected players and ranking range.")

    totals = summarize(breakdown, "country").sort_values(
        ["played", "country"], ascending=[False, True]
    )
    leaders = totals.loc[totals["played"] > 0].head(12)
    if (totals["played"] > 0).sum() > len(leaders):
        st.caption("The chart shows up to 12 countries by number of player results. The table includes all selected countries.")
    rates_chart(leaders, "country", "Country", sort=leaders["country"].tolist())
    with st.expander("Overall country totals", expanded=True):
        result_table(totals, ["country", "played", "wins", "losses", "win_rate"])
    with st.expander("Country totals by surface", expanded=True):
        result_table(
            breakdown.sort_values(["country", "surface"]),
            ["country", "surface", "played", "wins", "losses", "win_rate"],
        )


def compare_page(frame, labels):
    st.header("Compare players")
    candidates = frame.loc[frame["played"] > 0].sort_values("rank")["player_id"].unique().tolist()
    if len(candidates) < 2:
        st.info("Choose filters that leave at least two players with played matches to compare.")
        return
    selected = st.multiselect(
        "Players to compare",
        candidates,
        default=candidates[:2],
        format_func=labels.__getitem__,
        max_selections=4,
    )
    if len(selected) < 2:
        st.info("Select at least two players.")
        return

    comparison = frame.loc[frame["player_id"].isin(selected)].copy()
    comparison["comparison_player"] = comparison["player_id"].map(labels)
    st.caption("Select a player in the chart legend to highlight their results.")
    rates_chart(comparison, "surface", "Surface", series="comparison_player", sort=list(SURFACES))
    result_table(
        comparison.sort_values(["rank", "surface"]),
        ["rank", "player", "country", "surface", "played", "wins", "losses", "win_rate"],
    )


def main():
    st.html(STYLE)
    page = st.radio("Dashboard page", NAVIGATION, horizontal=True, label_visibility="collapsed")
    if page == "Methodology":
        methodology()
        return

    with st.sidebar:
        st.header("Filters")
        refresh = st.button("Refresh data", help="Query Supabase again before the five-minute cache expires.")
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

    cohort = players[["player_id", "player", "rank"]].drop_duplicates().sort_values("rank")
    labels = {
        row.player_id: f"{row.player} · #{row.rank}"
        for row in cohort.itertuples(index=False)
    }
    with st.sidebar:
        selected_players = st.multiselect("Player", list(labels), format_func=labels.__getitem__, placeholder="All players")
        countries = st.multiselect("Country", sorted(players["country"].unique()), placeholder="All countries")
        surfaces = st.multiselect("Surface", SURFACES, default=SURFACES)
        ranks = st.slider("January 6 ranking", *ALL_RANKS, ALL_RANKS)
        st.caption("Faster Hard and Slower Hard are project-defined surface groups.")

    frame = filter_players(players, selected_players, countries, surfaces, ranks)
    if frame.empty:
        st.info("No player results match these filters.")
        return

    if page == "Overview":
        overview(frame)
    elif page == "Players":
        players_page(frame)
    elif page == "Nationalities":
        nationality_page(frame, nationalities, countries, surfaces, bool(selected_players) or ranks != ALL_RANKS)
    elif page == "Compare":
        compare_page(frame, labels)


if __name__ == "__main__":
    main()
