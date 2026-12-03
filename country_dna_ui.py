"""Country profiles and one-player exclusion experiments."""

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
from research_ui import SURFACE_COLORS, flat_table, gap_text, rate_text, show_atlas_table
from star_impact import star_player_impact
from ui_components import sample_inputs


IMPACT_STYLES = """
<style>
.st-key-star-impact {
    background: linear-gradient(145deg, #eef3ee, #fffefa 65%);
    border-color: #cfdbd4;
}
.impact-metrics {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: .65rem;
}
.impact-metrics > div {
    min-width: 0;
    background: #fffefa;
    border: 1px solid #d9e2dc;
    border-radius: .65rem;
    padding: .8rem;
}
.impact-metrics span, .impact-metrics small {
    display: block;
    color: #3d5365;
    font-size: .78rem;
    line-height: 1.35;
}
.impact-metrics span { font-weight: 650; }
.impact-metrics strong {
    display: block;
    color: #14283d;
    font-size: clamp(1.15rem, 3vw, 1.75rem);
    font-variant-numeric: tabular-nums;
    line-height: 1.25;
    margin: .25rem 0;
}
@media (max-width: 760px) {
    .impact-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
"""

RATE_AXIS = alt.Axis(values=[0, .25, .5, .75, 1], format="%")
RATE_SCALE = alt.Scale(domain=[0, 1], nice=False)


def country_dna(players, nationalities):
    st.header("Country DNA")
    st.caption("Explore a country's surface profile and how much its record depends on one player.")
    countries = sorted(players["country"].unique(), key=lambda code: (country_name(code), code))
    country = st.selectbox(
        "Country", countries,
        format_func=country_label,
        key="dna_country",
    )
    name = country_name(country)
    with st.expander("Sample requirements"):
        min_players, min_outcomes = sample_inputs("dna")
    country_rows = players.loc[players["country"].eq(country)]
    total = outcome_summary(country_rows, "country").iloc[0]
    data, mismatch = country_surface_results(players, nationalities)
    data = mark_samples(data.loc[data["country"].eq(country)], min_players=min_players, min_outcomes=min_outcomes)
    if mismatch:
        st.warning("The nationality view totals differ from the player view. This profile uses verified player outcomes.")

    with st.container(key="cohort-metrics"):
        columns = st.columns(4)
        for column, (title, value) in zip(columns, [
            ("Active players", total["active_players"]), ("Outcomes", total["played"]),
            ("Wins", total["wins"]), ("Losses", total["losses"]),
        ]):
            column.metric(title, int(value), border=True)

    with st.container(border=True):
        st.subheader(f"{name} surface fingerprint")
        fingerprint_chart(data, name)
        _surface_summary(data)
        with st.expander("Inspect all four surfaces"):
            show_atlas_table(data)

    _star_impact(country_rows, country, min_players, min_outcomes)

    with st.expander("Highest-ranked cohort players"):
        st.caption("Ordered by January 6 ATP rank. Outcomes combine all four surfaces.")
        top = outcome_summary(country_rows, ["rank", "player"]).sort_values("rank").head(8)
        flat_table(top, {
            "rank": "Jan 6 rank", "player": "Player", "wins": "Wins",
            "losses": "Losses", "played": "Outcomes", "win_rate": "Win %",
        }, rates=["win_rate"])


def _surface_summary(data):
    supported = data.loc[data["sample"].eq("Meets minimum")]
    specialization = specialization_range(data)
    if specialization is None:
        st.info("At least two surfaces must meet both minimums to describe strongest, weakest, and specialization.")
        return

    highest, lowest = supported["win_rate"].max(), supported["win_rate"].min()
    if highest == lowest:
        st.write(f"The {len(supported)} qualifying surfaces share a {rate_text(highest)} win rate.")
    else:
        best = ", ".join(supported.loc[supported["win_rate"].eq(highest), "surface"])
        worst = ", ".join(supported.loc[supported["win_rate"].eq(lowest), "surface"])
        st.write(f"**Strongest observed** · {best} ({rate_text(highest)})  |  **Weakest observed** · {worst} ({rate_text(lowest)})")
    st.caption(
        f"Specialization spread · {specialization:.1f} pp. This is the range of cohort-relative advantages across qualifying surfaces."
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
    benchmark = base.mark_tick(color="#14283d", thickness=2, size=23).encode(
        x=alt.X("cohort_rate:Q", scale=RATE_SCALE, axis=RATE_AXIS),
    )
    labels = base.transform_filter("datum.played === 0").mark_text(
        align="left", dx=7, color="#495a6d",
    ).encode(x=alt.datum(0), text=alt.value("N/A"))
    chart = (bars + zero_rates + benchmark + labels).properties(height=212)
    st.altair_chart(chart, width="stretch")
    st.caption("Navy ticks mark the cohort win rate. Pale bars indicate results below the sample minimums.")


def _star_impact(country_rows, country, min_players, min_outcomes):
    st.html(IMPACT_STYLES)
    with st.container(border=True, key="star-impact"):
        st.subheader("Star Player Impact")
        st.caption("Compare the observed country record with the selected player's outcomes removed.")
        roster = summarize(country_rows, ["player_id", "player", "rank"]).sort_values(
            ["wins", "rank"], ascending=[False, True]
        )
        labels = {row.player_id: f"{row.player} · #{row.rank}" for row in roster.itertuples(index=False)}
        player_id = st.selectbox(
            "Player to leave out", list(labels), format_func=labels.__getitem__, key="dna_star_player",
        )
        summary, surfaces = star_player_impact(
            country_rows, country, player_id, min_players=min_players, min_outcomes=min_outcomes,
        )
        _impact_metrics(summary)
        st.caption(
            "Win share divides the player's wins by all country wins. "
            f"The adjusted rate requires {min_players:,} active players and {min_outcomes:,} outcomes."
        )
        _impact_chart(surfaces)
        with st.expander("Inspect before-and-after surface counts"):
            flat_table(surfaces, {
                "surface": "Surface", "before_win_rate": "All players", "after_win_rate": "Without player",
                "change_pp": "Change", "before_active_players": "Original players", "after_active_players": "Remaining players",
                "before_played": "Original outcomes", "after_played": "Remaining outcomes",
                "before_sample": "Original sample", "after_sample": "Remaining sample",
            }, rates=["before_win_rate", "after_win_rate"], gaps=["change_pp"])


def _impact_metrics(summary):
    def counts(prefix):
        return (
            f"{summary[f'{prefix}_active_players']:,} active · "
            f"{summary[f'{prefix}_played']:,} outcomes"
        )

    adjustment = "Adjusted minus original" if pd.notna(summary["change_pp"]) else "Comparison below minimums"
    st.html(f"""
      <div class="impact-metrics">
        <div><span>All players</span><strong>{rate_text(summary["before_win_rate"])}</strong>
          <small>{counts("before")} · {summary["before_sample"]}</small></div>
        <div><span>Without player</span><strong>{rate_text(summary["after_win_rate"])}</strong>
          <small>{counts("after")} · {summary["after_sample"]}</small></div>
        <div><span>Win-rate change</span><strong>{gap_text(summary["change_pp"])}</strong>
          <small>{adjustment}</small></div>
        <div><span>Share of country wins</span><strong>{rate_text(summary["win_share"])}</strong>
          <small>{summary["player_wins"]:,} of {summary["before_wins"]:,} wins</small></div>
      </div>
    """)


def _impact_chart(surfaces):
    series = pd.concat([
        surfaces[["surface", f"{prefix}_win_rate", f"{prefix}_active_players", f"{prefix}_played", f"{prefix}_sample"]]
        .rename(columns=lambda field: field.removeprefix(f"{prefix}_"))
        .assign(scenario=label)
        for prefix, label in (("before", "All players"), ("after", "Without player"))
    ], ignore_index=True)
    series["rate_label"] = series["win_rate"].map(rate_text)
    # Annotation for unavailable rates retains a hover target with the actual sample.
    series["plot_rate"] = series["win_rate"].fillna(0)
    base = alt.Chart(series).encode(
        x=alt.X("plot_rate:Q", title="Observed win percentage", scale=RATE_SCALE, axis=RATE_AXIS),
        y=alt.Y("surface:N", sort=list(SURFACES), title=None, axis=alt.Axis(labelOverlap=False)),
        yOffset=alt.YOffset("scenario:N"),
        color=alt.Color(
            "scenario:N", title=None,
            scale=alt.Scale(domain=["All players", "Without player"], range=["#14283d", "#267963"]),
            legend=alt.Legend(orient="bottom", columns=2),
        ),
        tooltip=[
            alt.Tooltip("surface:N", title="Surface"), alt.Tooltip("scenario:N", title="Group"),
            alt.Tooltip("rate_label:N", title="Win percentage"), alt.Tooltip("active_players:Q", title="Active players"),
            alt.Tooltip("played:Q", title="Outcomes"), alt.Tooltip("sample:N", title="Sample"),
        ],
    )
    bars = base.transform_filter("isValid(datum.win_rate)").mark_bar(size=9, cornerRadiusEnd=3)
    zero = base.transform_filter("datum.win_rate === 0").mark_circle(size=40)
    unavailable = base.transform_filter("!isValid(datum.win_rate)").mark_text(
        align="left", dx=5, fontSize=10,
    ).encode(text=alt.value("N/A"))
    st.altair_chart((bars + zero + unavailable).properties(height=238), width="stretch")
