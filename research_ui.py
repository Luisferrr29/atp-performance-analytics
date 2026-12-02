"""Presentation for the Discover and Surface Atlas pages."""

import base64
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from analytics import (
    SURFACES, country_surface_results, filter_players, mark_samples, surface_findings,
)

ALL_RANKS = (1, 100)
MIN_PLAYERS = 2
MIN_OUTCOMES = 10
SURFACE_COLORS = {
    "Clay": "#b45e47",
    "Grass": "#288365",
    "Faster Hard": "#3475a7",
    "Slower Hard": "#78648f",
}
ASSETS = Path(__file__).resolve().parent / "assets"
RESEARCH_QUESTION = (
    "Is nationality associated with stronger performance on specific court surfaces "
    "among the ATP Top 100?"
)
ATLAS_MODES = ("Win percentage", "Surface advantage", "Player outcomes")


def brand():
    st.html(ASSETS / "dashboard.css")
    st.html("""
        <div class="brand">
          <div class="brand-court" aria-hidden="true"><span></span></div>
          <div><strong>ATP Surface Intelligence</strong><small>January 6, 2025 ATP Top 100 cohort</small></div>
        </div>
    """)


def research_hero():
    photo = ASSETS / "hard-court.webp"
    background = "linear-gradient(110deg, #102438 20%, #274760 100%)"
    if photo.exists():
        encoded = base64.b64encode(photo.read_bytes()).decode("ascii")
        background = (
            "linear-gradient(90deg, #102438 5%, #102438ee 47%, #10243835),"
            f"url('data:image/webp;base64,{encoded}')"
        )
    st.html(f"""
        <section class="research-hero" style="background-image: {background}">
          <span class="eyebrow">2025 season research</span>
          <h1>{RESEARCH_QUESTION}</h1>
          <p>Compare country and surface results within the January 6 cohort, with the sample size behind each observed pattern.</p>
        </section>
    """)


def surface_key(surfaces=SURFACES):
    keys = "".join(
        f'<span><i aria-hidden="true" style="background:{SURFACE_COLORS[surface]}"></i>{surface}</span>'
        for surface in surfaces
    )
    st.html(f'<div class="surface-keys">{keys}</div>')


def rate_text(value):
    return "N/A" if pd.isna(value) else f"{value:.1%}"


def gap_text(value):
    return "N/A" if pd.isna(value) else f"{value:+.1f} pp"


def flat_table(frame, columns, rates=(), gaps=()):
    table = frame[list(columns)].copy()
    for name in rates:
        table[name] = table[name].map(rate_text)
    for name in gaps:
        table[name] = table[name].map(gap_text)
    st.dataframe(table.rename(columns=columns), hide_index=True, width="stretch")


def show_atlas_table(frame):
    flat_table(frame, {
        "country": "Country", "surface": "Surface", "active_players": "Active players",
        "played": "Outcomes", "wins": "Wins", "losses": "Losses", "win_rate": "Win %",
        "cohort_rate": "Cohort win %", "cohort_outcomes": "Cohort outcomes",
        "advantage_pp": "Advantage", "sample": "Sample",
    }, rates=["win_rate", "cohort_rate"], gaps=["advantage_pp"])


def surface_matrix(frame, mode, surfaces):
    if frame.empty:
        st.info("No countries or surfaces match these filters.")
        return

    data = frame.copy()
    eligible = data["sample"].eq("Meets minimum")
    data["win_label"] = data["win_rate"].map(rate_text)
    data["cohort_label"] = data["cohort_rate"].map(rate_text)
    data["gap_label"] = data["advantage_pp"].map(gap_text)
    if mode == "Player outcomes":
        data["cell"] = data["played"].map(lambda value: f"{value:,}")
        data["color_value"] = data["played"].where(data["played"] > 0)
        scale = alt.Scale(range=["#e8f0ed", "#8dbaae"])
        legend = alt.Legend(title="Outcomes", orient="bottom")
    elif mode == "Surface advantage":
        data["cell"] = data["gap_label"].where(eligible, "Low")
        data["color_value"] = data["advantage_pp"].where(eligible)
        maximum = max(10, data["color_value"].abs().max()) if eligible.any() else 10
        scale = alt.Scale(domain=[-maximum, 0, maximum], range=["#d89885", "#f2f1e9", "#8abcb0"])
        legend = alt.Legend(title="Advantage (pp)", orient="bottom")
    else:
        data["cell"] = data["win_label"].where(eligible, "Low")
        data["color_value"] = data["win_rate"].where(eligible)
        scale = alt.Scale(domain=[0, 1], range=["#edf1ec", "#8ab7a9"])
        legend = alt.Legend(title="Win percentage", format="%", orient="bottom")
    data.loc[data["played"].eq(0), "cell"] = "N/A"
    countries = data.groupby("country")["played"].sum().sort_values(ascending=False, kind="stable").index.tolist()

    base = alt.Chart(data).encode(
        x=alt.X("surface:N", sort=list(surfaces), title=None, scale=alt.Scale(padding=0.07),
                axis=alt.Axis(orient="top", labelAngle=0, labelExpr="split(datum.label, ' ')", ticks=False)),
        y=alt.Y("country:N", sort=countries, title=None, scale=alt.Scale(padding=0.12),
                axis=alt.Axis(ticks=False, labelPadding=8)),
        tooltip=[
            alt.Tooltip("country:N", title="Country"), alt.Tooltip("surface:N", title="Surface"),
            alt.Tooltip("active_players:Q", title="Active players"), alt.Tooltip("played:Q", title="Outcomes"),
            alt.Tooltip("wins:Q", title="Wins"), alt.Tooltip("losses:Q", title="Losses"),
            alt.Tooltip("win_label:N", title="Win percentage"),
            alt.Tooltip("cohort_label:N", title="Cohort surface win percentage"),
            alt.Tooltip("cohort_outcomes:Q", title="Cohort surface outcomes"),
            alt.Tooltip("gap_label:N", title="Surface advantage"), alt.Tooltip("sample:N", title="Sample status"),
        ],
    )
    # A neutral base keeps missing and low-sample cells visible in all three modes.
    background = base.mark_rect(color="#eeefe9", cornerRadius=4)
    colors = base.transform_filter("isValid(datum.color_value)").mark_rect(cornerRadius=4).encode(
        color=alt.Color("color_value:Q", scale=scale, legend=legend),
    )
    labels = base.mark_text(color="#14283d", fontSize=11, fontWeight=600).encode(text="cell:N")
    chart = (background + colors + labels).properties(
        height=max(54, len(countries) * 28),
        description=f"Country-by-surface results showing {mode.lower()}. The evidence table contains every cell.",
    ).configure_view(stroke=None).configure_axis(
        domain=False, grid=False, labelColor="#334b61", labelFontSize=11,
    )
    st.altair_chart(chart, width="stretch", theme=None)


def discover(players, nationalities):
    active = players.loc[players["played"] > 0]
    wins = int(active["wins"].sum())
    played = int(active["played"].sum())
    with st.container(key="cohort-metrics"):
        columns = st.columns(4)
        metrics = (
            ("Active players", active["player_id"].nunique()),
            ("Active countries", active["country"].nunique()),
            ("Player outcomes", played),
            ("Cohort win %", rate_text(wins / played) if played else "N/A"),
        )
        for column, (title, value) in zip(columns, metrics):
            column.metric(title, value, border=True)

    data, mismatch = country_surface_results(players, nationalities)
    data = mark_samples(data, min_players=MIN_PLAYERS, min_outcomes=MIN_OUTCOMES)
    if mismatch:
        st.warning("The nationality view totals differ from the player view. Results below use verified player outcomes.")

    with st.container(key="findings"):
        st.header("What Do the Data Suggest?")
        findings = surface_findings(data)
        if not findings:
            st.info("No nonzero country–surface gap meets the minimum sample requirements in the available results.")
        for finding in findings:
            direction = "above" if finding["advantage_pp"] > 0 else "below"
            st.markdown(
                f"**{finding['country']} on {finding['surface']}** was {abs(finding['advantage_pp']):.1f} "
                f"percentage points {direction} the cohort's surface win rate "
                f"({rate_text(finding['win_rate'])} vs {rate_text(finding['cohort_rate'])}). "
                f"The country sample has {finding['active_players']} active players and {finding['played']} outcomes. "
                f"The cohort benchmark has {finding['cohort_outcomes']:,} outcomes."
            )
        st.caption(
            f"Highlights show the largest positive and negative gaps among cells with at least "
            f"{MIN_PLAYERS} active players and {MIN_OUTCOMES} outcomes. These are observed patterns. "
            "Ranking, tournament selection, and the mix of players may contribute to the differences."
        )

    with st.container(border=True, key="surface-matrix"):
        st.header("Country performance by surface")
        st.caption("Surface advantage for up to eight countries with the most observed outcomes. Explore the full matrix in Surface Atlas.")
        surface_key()
        order = data.groupby("country")["played"].sum().nlargest(8)
        surface_matrix(data.loc[data["country"].isin(order[order > 0].index)], "Surface advantage", SURFACES)


def surface_atlas(players, nationalities):
    st.header("Surface Atlas")
    st.caption("Explore observed country results and compare each surface with the same-rank cohort.")
    with st.expander("Atlas filters"):
        selections = st.columns(2)
        with selections[0]:
            countries = st.multiselect("Countries", sorted(players["country"].unique()), placeholder="All countries", key="atlas_countries")
        with selections[1]:
            surfaces = st.multiselect("Surfaces", SURFACES, default=SURFACES, key="atlas_surfaces")
        ranks = st.slider("January 6 ranking range", *ALL_RANKS, ALL_RANKS, key="atlas_ranks")
        minimums = st.columns(2)
        min_players = minimums[0].number_input("Minimum active players", min_value=1, value=MIN_PLAYERS, key="atlas_min_players")
        min_outcomes = minimums[1].number_input("Minimum outcomes", min_value=1, value=MIN_OUTCOMES, key="atlas_min_outcomes")

    scoped = filter_players(players, [], [], SURFACES, ranks)
    data, mismatch = country_surface_results(
        scoped, nationalities if ranks == ALL_RANKS else None, surfaces=tuple(surfaces)
    )
    if countries:
        data = data.loc[data["country"].isin(countries)]
    if mismatch:
        st.warning("The nationality view totals differ from the player view. Results below use verified player outcomes.")

    data = mark_samples(data, min_players=min_players, min_outcomes=min_outcomes)
    mode = st.radio("Heatmap metric", ATLAS_MODES, horizontal=True, key="atlas_mode")
    with st.container(border=True, key="surface-matrix"):
        surface_key(surfaces)
        surface_matrix(data, mode, surfaces)
        st.caption(
            "Low marks a cell below either minimum. N/A marks a cell with zero outcomes. "
            "In Player outcomes mode, sparse cells still show their counts. "
            "The benchmark includes all countries and does not change with country or minimum-sample filters."
        )
    if not data.empty:
        with st.expander("Inspect underlying results"):
            show_atlas_table(data)


def methodology():
    st.header("Methodology and data sources")
    st.markdown(
        f"**Research question.** {RESEARCH_QUESTION} "
        "The study hypothesis is that some countries show different win-rate gaps across surfaces, "
        "even when the comparison is narrowed to similar baseline rankings."
    )
    with st.container(border=True):
        st.subheader("Study population")
        st.markdown(
            "The source study covers **1,076 match records**, **12 ATP tournaments**, and "
            "**214 tournament participants**. The analytical cohort is the ATP Top 100 as of "
            "January 6, 2025. Later rank changes leave membership fixed. A cohort player's record "
            "includes matches against opponents outside the Top 100. Walkovers are excluded."
        )
        st.markdown(
            "A match record tracks a distinct match. The dashboard counts competitive player outcomes. "
            "When both players belong to the cohort, the match contributes one win and one loss. "
            "When only one player belongs, it contributes that player's result."
        )
        surface_key()
        st.caption("The project defines four surface groups, including the Faster Hard and Slower Hard split.")

    st.subheader("Data engineering")
    st.markdown(
        "**Analytical lineage.** Tournament results provide match and opponent information. The January 6 ranking "
        "snapshot supplies cohort membership, rank, and player identity. The analysis joins results to the fixed "
        "cohort by player, applies the project's surface mapping, excludes walkovers, and aggregates wins and losses."
    )
    st.markdown(
        "**PostgreSQL relational model.** The analytical join relates player identities and the ranking snapshot "
        "to tournament match participants, then groups outcomes by player and surface or by country and surface. "
        "The app consumes the following two aggregate relations from Supabase:"
    )
    st.markdown(
        "- **`public.atp_top100_surface_stats`** has one row per cohort player and surface, with player ID, "
        "baseline rank, country code, wins, and losses.\n"
        "- **`public.atp_nationality_surface_stats`** has one row per country and surface, with aggregated wins and losses."
    )
    st.markdown(
        "**Read path.** Streamlit reads both views within a read-only PostgreSQL transaction and caches the results "
        "for five minutes. It reconciles country counts against the player view and recomputes them from player rows "
        "when the aggregates differ or a rank filter is applied. No database writes are part of this pipeline."
    )

    st.subheader("How to read the measures")
    st.markdown(
        "- **Win percentage** is total wins ÷ (total wins + total losses). Aggregates pool counts before dividing. "
        "A group with no outcomes shows N/A.\n"
        "- **Surface advantage** is the group win percentage minus the weighted cohort win percentage for the "
        "same surface and rank scope, in percentage points. The benchmark includes the focal group.\n"
        "- **Active players** counts distinct cohort players with at least one competitive outcome in the group. "
        "Discover requires at least two active players and ten outcomes per highlighted cell. Adjustable thresholds "
        "help readers flag sparse results.\n"
        "- **Specialization spread** is the highest minus lowest surface advantage across eligible surfaces. "
        "It requires at least two eligible surfaces.\n"
        "- **Ranking sensitivity** drops each focal-country player in turn from both the rank-band country and "
        "cohort rates. The displayed range describes how much the gap depends on those players."
    )

    st.subheader("Limits of the evidence")
    st.markdown(
        "The tournament selection, rank distribution, opponents, and uneven surface participation can influence "
        "the observed gaps. Results from the same player are repeated, and two cohort outcomes can share a match. "
        "The sensitivity range is descriptive and supplies no confidence interval. Comparing within rank bands "
        "can reduce some ranking differences while leaving variation inside each band. "
        "Country codes describe the nationality recorded in the study. Birthplace, training history, and causal "
        "effects require separate evidence."
    )
