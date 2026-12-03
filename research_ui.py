"""Presentation for the Discover and Surface Atlas pages."""

import base64
from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from analytics import (
    SURFACES, country_surface_results, filter_players, mark_samples, surface_findings,
)
from country_names import country_label

ALL_RANKS = (1, 100)
MIN_PLAYERS = 2
MIN_OUTCOMES = 10
DISCOVER_MIN_PLAYERS = 3
DISCOVER_MIN_OUTCOMES = 30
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


def surface_matrix(frame, mode, surfaces):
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
    if mode == "Player outcomes":
        data["cell"] = data["played"].map(lambda value: f"{value:,}")
        data.loc[low_sample, "cell"] += "*"
        data["color_value"] = data["played"].where(eligible)
        scale = alt.Scale(zero=True, range=["#e8f0ed", "#8dbaae"])
        legend = alt.Legend(title="Player outcomes", orient="bottom", gradientLength=140)
    elif mode == "Surface advantage":
        data["cell"] = data["gap_label"].where(eligible, "Low")
        data["color_value"] = data["advantage_pp"].where(eligible)
        maximum = max(10, data["color_value"].abs().max()) if eligible.any() else 10
        scale = alt.Scale(domain=[-maximum, maximum], domainMid=0, range=["#d99b89", "#f2f1e9", "#8abcb0"])
        legend = alt.Legend(
            title="Advantage (pp)", orient="bottom", gradientLength=140,
            values=[-maximum, 0, maximum], format=".0f",
        )
    else:
        data["cell"] = data["win_label"].where(eligible, "Low")
        data["color_value"] = data["win_rate"].where(eligible)
        scale = alt.Scale(domain=[0, 1], range=["#edf1ec", "#8ab7a9"])
        legend = alt.Legend(title="Win percentage", format="%", orient="bottom", gradientLength=140)
    data.loc[data["played"].eq(0), "cell"] = "N/A"
    countries = data.groupby("country")["played"].sum().sort_values(ascending=False, kind="stable").index.tolist()

    base = alt.Chart(data).encode(
        x=alt.X("surface:N", sort=list(surfaces), title=None, scale=alt.Scale(padding=0.08),
                axis=alt.Axis(
                    orient="top", labelAngle=0, labelOverlap=False, labelPadding=9, ticks=False,
                    labelExpr="datum.label === 'Faster Hard' ? ['Faster', 'Hard'] : "
                    "datum.label === 'Slower Hard' ? ['Slower', 'Hard'] : datum.label",
                )),
        y=alt.Y("country:N", sort=countries, title=None, scale=alt.Scale(padding=0.16),
                axis=alt.Axis(ticks=False, labelPadding=8)),
        tooltip=[
            alt.Tooltip("nationality:N", title="Country"), alt.Tooltip("surface:N", title="Surface"),
            alt.Tooltip("active_players:Q", title="Active players"), alt.Tooltip("played:Q", title="Outcomes"),
            alt.Tooltip("wins:Q", title="Wins"), alt.Tooltip("losses:Q", title="Losses"),
            alt.Tooltip("win_label:N", title="Win percentage"),
            alt.Tooltip("cohort_label:N", title="Cohort surface win percentage"),
            alt.Tooltip("cohort_outcomes:Q", title="Cohort surface outcomes"),
            alt.Tooltip("gap_label:N", title="Surface advantage"), alt.Tooltip("sample:N", title="Sample status"),
        ],
    )
    # Keep missing and low-sample cells distinct, including in outcome-count mode.
    background = base.mark_rect(color="#f0f1ee", cornerRadius=5)
    sparse = base.transform_filter("datum.sample === 'Low sample'").mark_rect(
        color="#f2e4d7", cornerRadius=5,
    )
    colors = base.transform_filter("isValid(datum.color_value)").mark_rect(cornerRadius=4).encode(
        color=alt.Color("color_value:Q", scale=scale, legend=legend),
    )
    labels = base.mark_text(color="#14283d", fontSize=11, fontWeight=600).encode(text="cell:N")
    cells = background + sparse
    if eligible.any():
        cells += colors
    chart = (cells + labels).properties(
        height=max(54, len(countries) * 32),
        description=f"Country-by-surface results showing {mode.lower()}. The evidence table contains every cell.",
    ).configure_view(stroke=None).configure_axis(
        domain=False, grid=False, labelColor="#334b61", labelFontSize=11,
    ).configure_legend(
        labelFontSize=10, titleFontSize=11, labelColor="#334b61", titleColor="#334b61",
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


def finding_cards(findings):
    cards = []
    for result in findings:
        name = escape(country_label(result["country"]))
        surface = result["surface"]
        accent = SURFACE_COLORS[surface]
        direction = "positive" if result["advantage_pp"] > 0 else "negative"
        cards.append(f"""
            <article class="finding-card" style="--surface-accent: {accent}">
              <div class="finding-card-title">
                <div><span>{surface}</span><h3>{name}</h3></div>
                <strong class="finding-gap finding-gap-{direction}">{gap_text(result["advantage_pp"])}</strong>
              </div>
              <dl class="finding-rates">
                <div><dt>Observed win rate</dt><dd>{rate_text(result["win_rate"])}</dd></div>
                <div><dt>Cohort benchmark</dt><dd>{rate_text(result["cohort_rate"])}</dd></div>
              </dl>
              <div class="finding-sample">
                <span>{result["active_players"]:,} active players · {result["played"]:,} outcomes</span>
                <span>Meets sample minimums</span>
              </div>
            </article>
        """)
    st.html(f'<div class="finding-grid">{"".join(cards)}</div>')


def surface_leaderboards(data, surfaces, *, min_players, min_outcomes):
    st.subheader("Surface leaders")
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


def discover(players, nationalities):
    st.html(ASSETS / "discover_atlas.css")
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
    if mismatch:
        st.warning("The nationality view totals differ from the player view. Results below use verified player outcomes.")

    st.header("What Do the Data Suggest?")
    with st.expander("Finding thresholds"):
        columns = st.columns(2)
        min_players = columns[0].number_input(
            "Minimum active players", min_value=1, value=DISCOVER_MIN_PLAYERS, key="discover_min_players",
        )
        min_outcomes = columns[1].number_input(
            "Minimum outcomes", min_value=1, value=DISCOVER_MIN_OUTCOMES, key="discover_min_outcomes",
        )
    data = mark_samples(data, min_players=min_players, min_outcomes=min_outcomes)
    findings = surface_findings(data.loc[data["advantage_pp"].abs().ge(0.05)])
    if findings:
        finding_cards(findings)
    else:
        st.info("No finding qualifies for a highlight at these sample minimums.")
    st.caption(
        "Highlights show the largest eligible gaps above and below the surface benchmarks. "
        f"Current minimums are {min_players} active players and {min_outcomes} outcomes per group. "
        "These are descriptive screening thresholds."
    )

    with st.container(key="discover-conclusion"):
        st.header("What Can We Actually Conclude?")
        st.write(findings_conclusion(data))
        st.caption(
            "Baseline rank, tournament selection, and player concentration can shape these patterns. "
            "The observed associations cannot establish a causal effect of nationality."
        )

    with st.container(border=True, key="surface-matrix"):
        st.header("Country performance by surface")
        st.caption("Surface advantage for up to eight countries with the most observed outcomes. Explore the full matrix in Surface Atlas.")
        surface_key()
        order = data.groupby("country")["played"].sum().nlargest(8)
        surface_matrix(data.loc[data["country"].isin(order[order > 0].index)], "Surface advantage", SURFACES)


def surface_atlas(players, nationalities):
    st.html(ASSETS / "discover_atlas.css")
    st.header("Surface Atlas")
    st.caption("Explore observed country results and compare each surface with the same-rank cohort.")
    with st.expander("Atlas filters"):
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
    data, mismatch = country_surface_results(
        scoped, nationalities if ranks == ALL_RANKS else None, surfaces=tuple(surfaces)
    )
    if countries:
        data = data.loc[data["country"].isin(countries)]
    if mismatch:
        st.warning("The nationality view totals differ from the player view. Results below use verified player outcomes.")

    data = mark_samples(data, min_players=min_players, min_outcomes=min_outcomes)
    mode = st.radio("Heatmap metric", ATLAS_MODES, horizontal=True, key="atlas_mode")
    show_all = st.checkbox("Show all countries", key="atlas_show_all")
    visible = atlas_countries(data, show_all=show_all)
    with st.container(border=True, key="surface-matrix"):
        surface_key(surfaces)
        if not data.empty and visible.empty:
            st.info("No selected country meets both sample minimums on any selected surface. Turn on Show all countries to inspect sparse results.")
        else:
            surface_matrix(visible, mode, surfaces)
        st.caption(
            "Warm neutral cells mark low samples. An asterisk identifies a low count in Player outcomes mode. "
            "Gray N/A cells have zero outcomes. The default shows countries with at least one eligible surface. "
            "The benchmark includes all countries and does not change with country or minimum-sample filters."
        )
    if not data.empty:
        surface_leaderboards(data, surfaces, min_players=min_players, min_outcomes=min_outcomes)
        if not visible.empty:
            with st.expander("Inspect underlying results"):
                show_atlas_table(visible)
