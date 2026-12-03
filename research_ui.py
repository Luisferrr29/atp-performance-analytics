"""Presentation for the Discover and Surface Atlas pages."""

from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from analytics import (
    SURFACES, country_surface_results, filter_players, mark_samples, surface_findings,
)
from country_names import country_label
from design import page_intro

ALL_RANKS = (1, 100)
MIN_PLAYERS = 2
MIN_OUTCOMES = 10
DISCOVER_MIN_PLAYERS = 3
DISCOVER_MIN_OUTCOMES = 30
SURFACE_COLORS = {
    "Clay": "#C77658",
    "Grass": "#238874",
    "Faster Hard": "#4587C8",
    "Slower Hard": "#8978B7",
}
ASSETS = Path(__file__).resolve().parent / "assets"
RESEARCH_QUESTION = (
    "Is nationality associated with stronger performance on specific court surfaces "
    "among the ATP Top 100?"
)
ATLAS_MODES = ("Win percentage", "Surface advantage", "Player outcomes")


def surface_key(surfaces=SURFACES):
    keys = "".join(
        f'<span><i aria-hidden="true" style="background:{SURFACE_COLORS[surface]}"></i>{surface}</span>'
        for surface in surfaces
    )
    st.html(f'<div class="surface-keys">{keys}</div>')


def rate_text(value):
    return "N/A" if pd.isna(value) else f"{value:.1%}"


def gap_text(value):
    if pd.isna(value):
        return "N/A"
    rounded = f"{value:+.1f}"
    return "0.0 pp" if rounded in ("+0.0", "-0.0") else f"{rounded} pp"


def flat_table(frame, columns, rates=(), gaps=()):
    table = frame[list(columns)].copy()
    for name in rates:
        table[name] = table[name].map(rate_text)
    for name in gaps:
        table[name] = table[name].map(gap_text)
    st.dataframe(table.rename(columns=columns), hide_index=True, width="stretch")


def show_atlas_table(frame):
    frame = frame.assign(country=frame["country"].map(country_label))
    flat_table(frame, {
        "country": "Country", "surface": "Surface", "active_players": "Active players",
        "played": "Outcomes", "wins": "Wins", "losses": "Losses", "win_rate": "Win %",
        "cohort_rate": "Cohort win %", "cohort_outcomes": "Cohort outcomes",
        "advantage_pp": "Advantage", "sample": "Sample",
    }, rates=["win_rate", "cohort_rate"], gaps=["advantage_pp"])


def atlas_countries(frame, *, show_all):
    """Keep whole country rows when any displayed surface meets both minimums."""
    if show_all:
        return frame
    eligible = frame.loc[frame["sample"].eq("Meets minimum"), "country"]
    return frame.loc[frame["country"].isin(eligible)]


def atlas_leaders(frame, surface, *, limit=3):
    """Rank only eligible country–surface cells by observed win rate."""
    eligible = frame.loc[frame["surface"].eq(surface) & frame["sample"].eq("Meets minimum")]
    return eligible.sort_values(
        ["win_rate", "played", "country"], ascending=[False, False, True],
    ).head(limit)


def surface_matrix(frame, mode, surfaces, *, focus_country=None):
    if frame.empty:
        st.info("No countries or surfaces match these filters.")
        return

    data = frame.copy()
    eligible = data["sample"].eq("Meets minimum")
    low_sample = data["sample"].eq("Low sample")
    data["nationality"] = data["country"].map(country_label)
    data["win_label"] = data["win_rate"].map(rate_text)
    data["cohort_label"] = data["cohort_rate"].map(rate_text)
    data["gap_label"] = data["advantage_pp"].map(gap_text)
    data["record_label"] = data["wins"].map(str) + "–" + data["losses"].map(str)
    if mode == "Player outcomes":
        data["cell"] = data["played"].map(lambda value: f"{value:,}")
        data.loc[low_sample, "cell"] += "*"
        data["color_value"] = data["played"].where(eligible)
        scale = alt.Scale(zero=True, range=["#edf1f6", "#9fb6d0"])
        legend = alt.Legend(title="Player outcomes")
    elif mode == "Surface advantage":
        data["cell"] = data["gap_label"].where(eligible, "Low")
        data["color_value"] = data["advantage_pp"].where(eligible)
        maximum = max(10, data["color_value"].abs().max()) if eligible.any() else 10
        scale = alt.Scale(domain=[-maximum, maximum], domainMid=0, range=["#dcaa96", "#f6f7f3", "#8abfaf"])
        legend = alt.Legend(
            title="Surface advantage (pp)", values=[-maximum, 0, maximum], format=".0f",
        )
    else:
        data["cell"] = data["win_label"].where(eligible, "Low")
        data["color_value"] = data["win_rate"].where(eligible)
        scale = alt.Scale(domain=[0, 1], range=["#edf5f1", "#8abfaf"])
        legend = alt.Legend(title="Win percentage", format="%")
    data.loc[data["played"].eq(0), "cell"] = "—"
    countries = data.groupby("country")["played"].sum().sort_values(ascending=False, kind="stable").index.tolist()

    base = alt.Chart(data).encode(
        x=alt.X(
            "surface:N", sort=list(surfaces), title=None,
            scale=alt.Scale(paddingInner=0.10, paddingOuter=0.02),
            axis=alt.Axis(
                orient="top", labelAngle=0, labelOverlap=False, labelPadding=21, labelLineHeight=14,
                ticks=False,
                labelExpr="width >= 480 ? datum.label : datum.label === 'Faster Hard' ? ['Faster', 'Hard'] : "
                "datum.label === 'Slower Hard' ? ['Slower', 'Hard'] : datum.label",
            ),
        ),
        y=alt.Y(
            "country:N", sort=countries, title=None,
            scale=alt.Scale(paddingInner=0.18, paddingOuter=0.03),
            axis=alt.Axis(ticks=False, labelPadding=7),
        ),
    )
    background = base.mark_rect(color="#eef0f0", cornerRadius=6)
    sparse = base.transform_filter("datum.sample === 'Low sample'").mark_rect(
        color="#f2e7df", cornerRadius=6,
    )
    cells = background + sparse
    if eligible.any():
        colors = base.transform_filter("isValid(datum.color_value)").mark_rect(cornerRadius=6).encode(
            color=alt.Color("color_value:Q", scale=scale, legend=legend),
        )
        cells += colors

    labels = base.mark_text(fontSize=12, fontWeight=700).encode(
        text="cell:N",
        color=alt.condition("datum.played > 0", alt.value("#17283A"), alt.value("#68798A")),
    )
    if focus_country:
        cells += base.transform_filter(alt.datum.country == focus_country).mark_rect(
            fillOpacity=0, stroke="#197461", strokeWidth=1.8, cornerRadius=6,
        )
    # The clear hit area carries the tooltip and focus border over every cell, including empty cells.
    hover = alt.selection_point(fields=["country", "surface"], on="pointerover", clear="pointerout", empty=False)
    hit_area = base.mark_rect(fill="#ffffff", fillOpacity=0, cornerRadius=6, strokeWidth=2, cursor="crosshair").encode(
        stroke=alt.condition(hover, alt.value("#102238"), alt.value("transparent")),
        tooltip=[
            alt.Tooltip("nationality:N", title="Country"), alt.Tooltip("surface:N", title="Surface"),
            alt.Tooltip("active_players:Q", title="Active players"), alt.Tooltip("played:Q", title="Outcomes"),
            alt.Tooltip("record_label:N", title="Win–loss record"),
            alt.Tooltip("win_label:N", title="Win percentage"),
            alt.Tooltip("cohort_label:N", title="Cohort win percentage"),
            alt.Tooltip("cohort_outcomes:Q", title="Cohort surface outcomes"),
            alt.Tooltip("gap_label:N", title="Surface advantage"), alt.Tooltip("sample:N", title="Sample status"),
        ],
    ).add_params(hover)
    chart = (cells + labels + hit_area).properties(
        height=max(40, len(countries) * 31),
        description=f"Country-by-surface results showing {mode.lower()}. Cell details are also available in the evidence table.",
    ).configure(
        font="DM Sans, system-ui, sans-serif",
    ).configure_view(stroke=None).configure_axis(
        domain=False, grid=False, labelColor="#17283A", labelFontSize=12, labelFontWeight=700,
    ).configure_legend(
        orient="bottom", direction="horizontal", gradientLength=150, gradientThickness=8,
        labelFontSize=11, titleFontSize=12, labelColor="#17283A", titleColor="#17283A",
    )
    st.altair_chart(chart, width="stretch", theme=None)


def findings_conclusion(data):
    eligible = data.loc[data["sample"].eq("Meets minimum")]
    if eligible.empty:
        return "The available outcomes do not support any country–surface comparison at these minimums."

    countries = eligible["country"].nunique()
    surfaces = eligible["surface"].nunique()
    gaps = eligible["advantage_pp"]
    above, below = int(gaps.ge(0.05).sum()), int(gaps.le(-0.05).sum())
    near_benchmark = len(eligible) - above - below
    count = len(eligible)
    scope = (
        f"{count} country–surface {'group' if count == 1 else 'groups'} met the minimums across "
        f"{countries} {'country' if countries == 1 else 'countries'} and "
        f"{surfaces} {'surface' if surfaces == 1 else 'surfaces'}. "
    )
    if not above and not below:
        return scope + "Each eligible group was within 0.05 percentage points of its surface benchmark."

    summary = (
        f"Observed rates were above the benchmark in {above} {'group' if above == 1 else 'groups'} "
        f"and below it in {below}"
    )
    if near_benchmark:
        summary += f", with {near_benchmark} within 0.05 percentage points of the benchmark"
    by_country = eligible.groupby("country")["advantage_pp"].agg(["min", "max"])
    reversals = int((by_country["min"].le(-0.05) & by_country["max"].ge(0.05)).sum())
    if reversals == 1:
        return scope + summary + ". One country had gaps in opposite directions across eligible surfaces."
    if reversals:
        return scope + summary + f". For {reversals} countries, gaps went in opposite directions across eligible surfaces."
    return scope + summary + "."


def surface_leaderboards(data, surfaces, *, min_players, min_outcomes):
    st.caption(
        "Up to three countries per surface, ranked by observed win percentage. "
        f"Each group has at least {min_players} active players and {min_outcomes} outcomes."
    )
    cards = []
    for surface in surfaces:
        leaders = atlas_leaders(data, surface)
        rows = []
        for result in leaders.itertuples(index=False):
            rows.append(f"""
              <li><div class="leader-name">{escape(country_label(result.country))}</div>
                  <strong>{rate_text(result.win_rate)}</strong>
                  <small>{result.active_players:,} players · {result.played:,} outcomes</small></li>
            """)
        board = f'<ol>{"".join(rows)}</ol>' if rows else '<p>No country meets both minimums.</p>'
        cards.append(f"""
          <article class="surface-leader-card" style="--surface-accent: {SURFACE_COLORS[surface]}">
            <h4>{surface}</h4>{board}
          </article>
        """)
    st.html(f'<div class="surface-leader-grid">{"".join(cards)}</div>')


def atlas_standouts(data):
    st.subheader("Which Countries Stand Out?")
    st.caption("Largest supported gaps from the cohort benchmark on each group’s surface.")
    findings = surface_findings(data.loc[data["advantage_pp"].abs().ge(0.05)])
    if not findings:
        st.info("No supported group has a gap that rounds to at least 0.1 percentage points.")
        return

    cards = []
    for row in findings:
        surface = row["surface"]
        accent = SURFACE_COLORS[surface]
        country = escape(country_label(row["country"]))
        gap = row["advantage_pp"]
        direction = "above" if gap > 0 else "below"
        cards.append(f"""
          <article class="atlas-standout" style="--surface-accent: {accent};"
                   aria-label="{country} on {surface}">
            <span class="atlas-standout-direction">Largest gap {direction} benchmark</span>
            <div class="atlas-standout-heading">
              <div><h4>{country}</h4><span class="atlas-court-label">{surface}</span></div>
              <strong>{gap_text(gap)}</strong>
            </div>
            <div class="atlas-rate-track" aria-hidden="true">
              <span style="width: {row["win_rate"]:.2%}"></span>
              <i style="left: {row["cohort_rate"]:.2%}"></i>
            </div>
            <div class="atlas-rate-labels">
              <span>Observed <strong>{rate_text(row["win_rate"])}</strong></span>
              <span>Cohort <strong>{rate_text(row["cohort_rate"])}</strong></span>
            </div>
            <p>{row["active_players"]:,} active players · {row["played"]:,} outcomes</p>
          </article>
        """)
    st.html(f'<div class="atlas-standout-grid">{"".join(cards)}</div>')


def _atlas_country_profile(data, country, mode, ranks):
    profile = data.loc[data["country"].eq(country)]
    name = escape(country_label(country))
    cards = []
    for row in profile.itertuples(index=False):
        supported = row.sample == "Meets minimum"
        benchmark = rate_text(row.cohort_rate)
        if mode == "Surface advantage":
            metric = gap_text(row.advantage_pp) if supported else "N/A"
            comparison = f"Observed {rate_text(row.win_rate)} · Cohort {benchmark}"
        elif mode == "Player outcomes":
            metric = f"{row.played:,}"
            comparison = f"Observed {rate_text(row.win_rate)} · Cohort {benchmark}"
        else:
            metric = rate_text(row.win_rate)
            comparison = f"Cohort {benchmark}"
            if supported:
                comparison += f" · {gap_text(row.advantage_pp)}"

        sample = f"{row.active_players:,} active {'player' if row.active_players == 1 else 'players'}"
        if mode != "Player outcomes":
            sample += f" · {row.played:,} {'outcome' if row.played == 1 else 'outcomes'}"
        rate_track = ""
        if supported:
            rate_track = f"""
              <div class="atlas-rate-track" aria-hidden="true">
                <span style="width: {row.win_rate:.2%}"></span>
                <i style="left: {row.cohort_rate:.2%}"></i>
              </div>
            """
        cards.append(f"""
          <article class="atlas-profile-court{' atlas-profile-low' if not supported else ''}"
                   style="--surface-accent: {SURFACE_COLORS[row.surface]}">
            <div class="atlas-profile-court-heading">
              <h4>{row.surface}</h4><strong>{metric}</strong>
            </div>
            <p>{sample} <span class="atlas-profile-status">{row.sample}</span></p>
            {rate_track}
            <p class="atlas-profile-reference">{comparison}</p>
          </article>
        """)
    st.html(f"""
      <section class="atlas-profile" aria-label="{name} surface profile">
        <div class="atlas-profile-heading">
          <p>Country profile</p><h3>{name}</h3>
          <p>{mode} · Ranks {ranks[0]}–{ranks[1]} · All four surfaces</p>
        </div>
        <div class="atlas-profile-courts">{"".join(cards)}</div>
      </section>
    """)
    st.caption(
        "Bars show observed win rate, with a tick at the cohort rate. "
        "Advantage is available when both sample minimums are met."
    )


def _atlas_matrix_panel(data, visible, mode, surfaces, *, focus_country=None):
    with st.container(border=True, key="atlas-matrix"):
        available = data["country"].nunique()
        displayed = visible["country"].nunique()
        if available:
            qualified = int(visible["sample"].eq("Meets minimum").sum())
            st.html(f"""
              <div class="atlas-matrix-heading">
                <h3>Country performance</h3>
                <p>{displayed} of {available} {"country" if available == 1 else "countries"} shown
                   · {qualified} eligible {"group" if qualified == 1 else "groups"}</p>
              </div>
            """)
        if not data.empty and visible.empty:
            st.info("No selected country meets both sample minimums on any selected surface. Turn on Show all countries to inspect sparse results.")
        else:
            surface_matrix(visible, mode, surfaces, focus_country=focus_country)
        if not visible.empty:
            st.html("""
              <div class="atlas-sample-key">
                <span><i class="atlas-low-key" aria-hidden="true"></i>Low sample</span>
                <span><i class="atlas-missing-key" aria-hidden="true"></i>No outcomes</span>
              </div>
            """)
            footnote = "Cohort benchmarks include all countries within the selected rank range."
            if mode == "Player outcomes":
                footnote = "An asterisk marks a count below the sample minimums. " + footnote
            st.caption(footnote)


def surface_atlas(players, nationalities):
    st.html(ASSETS / "atlas.css")
    page_intro(
        "Surface Atlas",
        "Compare countries court by court, with the cohort benchmark and sample size behind every result.",
    )
    with st.expander("Atlas filters"):
        st.caption(
            f"Atlas starts at {MIN_PLAYERS} active players and {MIN_OUTCOMES} outcomes to explore smaller groups. "
            f"Discover starts its featured findings at {DISCOVER_MIN_PLAYERS} active players and {DISCOVER_MIN_OUTCOMES} outcomes. "
            "These minimums qualify results for display. Statistical significance requires a separate test."
        )
        selections = st.columns(2)
        with selections[0]:
            countries = st.multiselect(
                "Countries", sorted(players["country"].unique(), key=country_label),
                format_func=country_label, placeholder="All countries", key="atlas_countries",
            )
        with selections[1]:
            surfaces = st.multiselect("Surfaces", SURFACES, default=SURFACES, key="atlas_surfaces")
        ranks = st.slider("January 6 ranking range", *ALL_RANKS, ALL_RANKS, key="atlas_ranks")
        minimums = st.columns(2)
        min_players = minimums[0].number_input("Minimum active players", min_value=1, value=MIN_PLAYERS, key="atlas_min_players")
        min_outcomes = minimums[1].number_input("Minimum outcomes", min_value=1, value=MIN_OUTCOMES, key="atlas_min_outcomes")

    scoped = filter_players(players, [], [], SURFACES, ranks)
    full_profile, mismatch = country_surface_results(scoped, nationalities if ranks == ALL_RANKS else None)
    full_profile = mark_samples(full_profile, min_players=min_players, min_outcomes=min_outcomes)
    data = full_profile.loc[full_profile["surface"].isin(surfaces)]
    if countries:
        data = data.loc[data["country"].isin(countries)]
    if mismatch:
        st.warning("The nationality view totals differ from the player view. Results below use verified player outcomes.")

    focus_country = None
    with st.container(key="atlas-toolbar"):
        measure, scope = st.columns([3, 1], vertical_alignment="center")
        mode = measure.radio(
            "Heatmap metric", ATLAS_MODES, horizontal=True, key="atlas_mode", label_visibility="collapsed",
        )
        show_all = scope.checkbox("Show all countries", key="atlas_show_all")
        visible = atlas_countries(data, show_all=show_all)
        if not visible.empty:
            focus_options = sorted(visible["country"].unique(), key=country_label)
            focus_key = "atlas_focus_country"
            if st.session_state.get(focus_key) not in focus_options:
                st.session_state.pop(focus_key, None)
            focus_country = st.selectbox(
                "Focus a country", focus_options, format_func=country_label, index=None,
                placeholder="Select a country for its surface profile", key=focus_key,
            )
    if data.empty:
        _atlas_matrix_panel(data, visible, mode, surfaces)
        return

    with st.container(key="atlas-workspace"):
        matrix, evidence = st.columns([2.4, 1], gap="medium")
        with matrix:
            _atlas_matrix_panel(data, visible, mode, surfaces, focus_country=focus_country)
            if not visible.empty:
                with st.expander("Inspect underlying results"):
                    show_atlas_table(visible)
        with evidence:
            if focus_country:
                _atlas_country_profile(full_profile, focus_country, mode, ranks)
            else:
                atlas_standouts(data)
    with st.expander("Surface leaders"):
        surface_leaderboards(data, surfaces, min_players=min_players, min_outcomes=min_outcomes)
