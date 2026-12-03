"""National surface profiles and one-player exclusion experiments."""

from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from analytics import (
    SURFACES,
    country_surface_results,
    mark_samples,
    outcome_summary,
    specialization_range,
    summarize,
)
from country_names import country_label, country_name
from research_ui import MIN_OUTCOMES, MIN_PLAYERS, SURFACE_COLORS, flat_table, gap_text, rate_text, show_atlas_table
from star_impact import star_player_impact
from ui_components import sample_inputs

STYLES = Path(__file__).resolve().parent / "assets" / "country-dna.css"
RATE_AXIS = alt.Axis(values=[0, .25, .5, .75, 1], format="%")
RATE_SCALE = alt.Scale(domain=[0, 1], nice=False)
BEFORE_COLOR = "#193650"
AFTER_COLOR = "#238874"


def country_dna(players, nationalities):
    st.html(STYLES)
    countries = sorted(players["country"].unique(), key=lambda code: (country_name(code), code))
    selector, filters = st.columns([3, 2], vertical_alignment="bottom")
    country = selector.selectbox("Country", countries, format_func=country_label, key="dna_country")
    with filters.expander("Sample requirements"):
        st.caption(
            f"The exploratory default of {MIN_PLAYERS} active players and {MIN_OUTCOMES} outcomes keeps smaller "
            "national samples visible for inspection. Sparse rates are labeled, and a player-removal comparison "
            "requires both scenarios to meet the selected minimums."
        )
        min_players, min_outcomes = sample_inputs("dna")

    country_rows = players.loc[players["country"].eq(country)]
    total = outcome_summary(country_rows, "country").iloc[0]
    data, mismatch = country_surface_results(players, nationalities)
    data = mark_samples(data.loc[data["country"].eq(country)], min_players=min_players, min_outcomes=min_outcomes)
    if mismatch:
        st.warning("The nationality view totals differ from the player view. This profile uses verified player outcomes.")

    name = country_name(country)
    _profile(name, country, country_rows["player_id"].nunique(), total, data)
    st.header(f"{name} surface fingerprint")
    _fingerprint(data)
    _surface_summary(data)
    with st.expander("Explore surface benchmarks and counts"):
        fingerprint_chart(data, name)
        show_atlas_table(data)

    _star_impact(country_rows, country, min_players, min_outcomes)

    with st.expander("Highest-ranked cohort players"):
        top = outcome_summary(country_rows, ["rank", "player"]).sort_values("rank").head(8)
        flat_table(top, {
            "rank": "Jan 6 rank", "player": "Player", "wins": "Wins",
            "losses": "Losses", "played": "Outcomes", "win_rate": "Win %",
        }, rates=["win_rate"])


def _profile(name, country, count, total, frame):
    eligible = frame.loc[frame["sample"].eq("Meets minimum")]
    if eligible.empty:
        pattern = "No surface currently meets both sample minimums."
    elif len(eligible) == 1:
        pattern = f"{eligible['surface'].iat[0]} is the only surface that meets both sample minimums."
    else:
        highest = eligible["win_rate"].max()
        leading = ", ".join(eligible.loc[eligible["win_rate"].eq(highest), "surface"])
        pattern = f"Highest observed win rate among qualifying surfaces · {leading} at {rate_text(highest)}."
    st.html(f"""
      <section class="dna-profile" aria-labelledby="dna-title">
        <div>
          <h1 class="dna-title" id="dna-title"><span class="dna-kicker">Country DNA</span>{escape(name)}</h1>
          <span class="dna-country-code" aria-label="Nationality code {escape(country)}">{escape(country)}</span>
          <p class="dna-pattern">{escape(pattern)}</p>
        </div>
        <dl class="dna-overview">
          <div><dt>Cohort players</dt><dd>{count:,}</dd>
            <dd class="dna-metric-detail">{total['active_players']:,} with outcomes</dd></div>
          <div><dt>Win percentage</dt><dd>{rate_text(total['win_rate'])}</dd>
            <dd class="dna-metric-detail">{total['wins']:,} wins · {total['losses']:,} losses</dd></div>
          <div><dt>Player outcomes</dt><dd>{total['played']:,}</dd>
            <dd class="dna-metric-detail">Across all four surfaces</dd></div>
        </dl>
      </section>
    """)


def _meter(rate, benchmark=None):
    width = f"{rate:.1%}" if pd.notna(rate) else "0%"
    tick = (
        f'<span class="dna-meter-benchmark" style="--dna-reference:{benchmark:.1%}"></span>'
        if pd.notna(benchmark) else ""
    )
    return f'<div class="dna-meter" aria-hidden="true"><span class="dna-meter-fill" style="--dna-rate:{width}"></span>{tick}</div>'


def _fingerprint(frame):
    cards = []
    for row in frame.itertuples(index=False):
        label = f"{gap_text(row.advantage_pp)} vs cohort" if pd.notna(row.advantage_pp) else "Cohort gap unavailable"
        status = (
            f'<small class="dna-sample-status">{escape(row.sample)}</small>'
            if row.sample != "Meets minimum" else ""
        )
        cards.append(f"""
          <article class="dna-surface-card" data-sample="{escape(row.sample)}" style="--dna-surface:{SURFACE_COLORS[row.surface]}">
            <h3 class="dna-surface-name">{escape(row.surface)}</h3>
            <strong class="dna-rate" aria-label="Win percentage {rate_text(row.win_rate)}">{rate_text(row.win_rate)}</strong>
            {_meter(row.win_rate, row.cohort_rate)}
            <small class="dna-gap">{label}</small>
            <small>{row.active_players:,} active · {row.played:,} outcomes</small>
            {status}
          </article>
        """)
    st.html(f'<div class="dna-fingerprint">{"".join(cards)}</div>')
    st.caption("Navy markers show the cohort win rate on each surface.")


def _surface_summary(data):
    supported = data.loc[data["sample"].eq("Meets minimum")]
    spread = specialization_range(data)
    if spread is not None:
        lowest, highest = supported["win_rate"].min(), supported["win_rate"].max()
        low = ", ".join(supported.loc[supported["win_rate"].eq(lowest), "surface"])
        least_successful = f"Lowest qualifying rate · {low}, {rate_text(lowest)}. " if highest != lowest else ""
        st.caption(
            f"{least_successful}Specialization spread · {spread:.1f} pp across qualifying cohort-relative advantages."
        )


def fingerprint_chart(frame, name):
    data = frame.assign(
        country_name=name,
        surface_label=frame.apply(
            lambda row: f"{row['surface']}|{row['active_players']} active · {row['played']} outcomes",
            axis=1,
        ),
        win_label=frame["win_rate"].map(rate_text),
        cohort_label=frame["cohort_rate"].map(rate_text),
        gap_label=frame["advantage_pp"].map(gap_text),
    )
    order = data.set_index("surface")["surface_label"].reindex(SURFACES).tolist()
    y = alt.Y(
        "surface_label:N", title=None, sort=order,
        axis=alt.Axis(
            labelExpr="split(datum.label, '|')", labelOverlap=False,
            labelLimit=150, labelLineHeight=14, labelPadding=6,
        ),
    )
    x = alt.X("win_rate:Q", title="Win percentage", scale=RATE_SCALE, axis=RATE_AXIS)
    base = alt.Chart(data).encode(y=y)
    colors = alt.Scale(domain=list(SURFACE_COLORS), range=list(SURFACE_COLORS.values()))
    bars = base.mark_bar(size=16, cornerRadiusEnd=4).encode(
        x=x,
        color=alt.Color("surface:N", scale=colors, legend=None),
        opacity=alt.condition("datum.sample === 'Meets minimum'", alt.value(0.92), alt.value(0.42)),
        tooltip=[
            alt.Tooltip("country_name:N", title="Country"), alt.Tooltip("surface:N", title="Surface"),
            alt.Tooltip("win_label:N", title="Country win %"), alt.Tooltip("cohort_label:N", title="Cohort win %"),
            alt.Tooltip("gap_label:N", title="Advantage"), alt.Tooltip("active_players:Q", title="Active players"),
            alt.Tooltip("played:Q", title="Outcomes"), alt.Tooltip("sample:N", title="Sample"),
        ],
    )
    zero_rates = bars.transform_filter("datum.played > 0 && datum.win_rate === 0").mark_circle(size=55)
    benchmark = base.mark_tick(color="#102238", thickness=2, size=23).encode(
        x=alt.X("cohort_rate:Q", scale=RATE_SCALE, axis=RATE_AXIS),
    )
    labels = base.transform_filter("datum.played === 0").mark_text(
        align="left", dx=7, color="#526578",
    ).encode(x=alt.datum(0), text=alt.value("N/A"))
    st.altair_chart((bars + zero_rates + benchmark + labels).properties(height=212), width="stretch")


def _star_impact(country_rows, country, min_players, min_outcomes):
    with st.container(border=True, key="star-impact"):
        st.header("Star Player Impact")
        roster = summarize(country_rows, ["player_id", "player", "rank"]).sort_values(
            ["wins", "rank"], ascending=[False, True]
        )
        labels = {row.player_id: f"{row.player} · ATP #{row.rank}" for row in roster.itertuples(index=False)}
        player_id = st.selectbox("Player to leave out", list(labels), format_func=labels.__getitem__, key="dna_star_player")
        summary, surfaces = star_player_impact(
            country_rows, country, player_id, min_players=min_players, min_outcomes=min_outcomes,
        )
        player = roster.loc[roster["player_id"].eq(player_id), "player"].iat[0]
        _impact_metrics(summary, player)
        player_unit = "player" if min_players == 1 else "players"
        outcome_unit = "outcome" if min_outcomes == 1 else "outcomes"
        st.caption(
            f"Adjusted rates require at least {min_players:,} active {player_unit} and {min_outcomes:,} {outcome_unit}. "
            "The difference describes how the country’s observed record changes when those outcomes are removed."
        )
        st.markdown("**Surface-by-surface changes**")
        _impact_chart(surfaces)
        with st.expander("Inspect before-and-after surface counts"):
            flat_table(surfaces, {
                "surface": "Surface", "before_win_rate": "All players", "after_win_rate": "Without player",
                "change_pp": "Change", "before_active_players": "Original players", "after_active_players": "Remaining players",
                "before_played": "Original outcomes", "after_played": "Remaining outcomes",
                "before_sample": "Original sample", "after_sample": "Remaining sample",
            }, rates=["before_win_rate", "after_win_rate"], gaps=["change_pp"])


def _impact_metrics(summary, player):
    def scenario(prefix, label, css_class=""):
        rate = summary[f"{prefix}_win_rate"]
        return f"""
          <div class="dna-impact-scenario {css_class}">
            <span class="dna-scenario-label">{escape(label)}</span>
            <strong class="dna-impact-value">{rate_text(rate)}</strong>
            {_meter(rate)}
            <small>{summary[f'{prefix}_active_players']:,} active · {summary[f'{prefix}_played']:,} outcomes</small>
            <small>{escape(summary[f'{prefix}_sample'])}</small>
          </div>
        """

    adjustment = "Adjusted minus original" if pd.notna(summary["change_pp"]) else "Comparison below minimums"
    st.html(f"""
      <div class="dna-impact-scenarios">
        {scenario("before", "With all players")}
        <span class="dna-impact-versus" aria-label="versus">VS</span>
        {scenario("after", f"Without {player}", "dna-impact-adjusted")}
      </div>
      <dl class="dna-impact-reading">
        <div><dt>Win-rate change</dt><dd>{gap_text(summary["change_pp"])}</dd>
          <dd class="dna-metric-detail">{adjustment}</dd></div>
        <div><dt>Share of country victories</dt><dd>{rate_text(summary["win_share"])}</dd>
          <dd class="dna-metric-detail">{summary["player_wins"]:,} of {summary["before_wins"]:,} wins</dd></div>
      </dl>
    """)


def _impact_chart(surfaces):
    surfaces = surfaces.assign(
        surface_label=surfaces["surface"] + "|" + surfaces["change_pp"].map(gap_text),
        gap_label=surfaces["change_pp"].map(gap_text),
    )
    series = pd.concat([
        surfaces[["surface", "surface_label", "gap_label", f"{prefix}_win_rate", f"{prefix}_active_players",
                  f"{prefix}_played", f"{prefix}_sample"]]
        .rename(columns=lambda field: field.removeprefix(f"{prefix}_"))
        .assign(scenario=label)
        for prefix, label in (("before", "All players"), ("after", "Without player"))
    ], ignore_index=True)
    series["rate_label"] = series["win_rate"].map(rate_text)
    series["plot_rate"] = series["win_rate"].fillna(0)
    series["track_end"] = 1
    order = ["All players", "Without player"]
    base = alt.Chart(series).encode(
        y=alt.Y(
            "surface_label:N", sort=surfaces["surface_label"].tolist(), title=None,
            axis=alt.Axis(labelExpr="split(datum.label, '|')", labelLineHeight=15, labelOverlap=False, labelPadding=7),
        ),
        yOffset=alt.YOffset("scenario:N", sort=order),
        tooltip=[
            alt.Tooltip("surface:N", title="Surface"), alt.Tooltip("scenario:N", title="Group"),
            alt.Tooltip("rate_label:N", title="Win percentage"), alt.Tooltip("active_players:Q", title="Active players"),
            alt.Tooltip("played:Q", title="Outcomes"), alt.Tooltip("sample:N", title="Sample"),
            alt.Tooltip("gap_label:N", title="Win-rate change"),
        ],
    )
    tracks = base.mark_bar(size=9, cornerRadiusEnd=3, color="#eef2ef").encode(
        x=alt.X("track_end:Q", title="Observed win percentage", scale=RATE_SCALE, axis=RATE_AXIS)
    )
    foreground = base.encode(
        x=alt.X("plot_rate:Q", title="Observed win percentage", scale=RATE_SCALE, axis=RATE_AXIS),
        color=alt.Color(
            "scenario:N", title=None, scale=alt.Scale(domain=order, range=[BEFORE_COLOR, AFTER_COLOR]), legend=None,
        ),
    )
    bars = foreground.transform_filter("isValid(datum.win_rate)").mark_bar(size=9, cornerRadiusEnd=3)
    zero = foreground.transform_filter("datum.win_rate === 0").mark_circle(size=40)
    unavailable = foreground.transform_filter("!isValid(datum.win_rate)").mark_text(
        align="left", dx=5, fontSize=11,
    ).encode(text=alt.value("N/A"))
    st.html(f"""
      <div class="dna-chart-key">
        <span><i aria-hidden="true" style="--dna-key-color:{BEFORE_COLOR}"></i>With all players</span>
        <span><i aria-hidden="true" style="--dna-key-color:{AFTER_COLOR}"></i>Without player</span>
      </div>
    """)
    st.altair_chart((tracks + bars + zero + unavailable).properties(height=226), width="stretch")
