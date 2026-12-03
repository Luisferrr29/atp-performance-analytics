"""Descriptive comparisons of two countries in the same rank and surface scope."""

from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from analytics import SURFACES, country_comparison, filter_players
from country_names import country_label, country_name
from design import page_intro
from research_ui import ALL_RANKS, SURFACE_COLORS, gap_text, rate_text, show_atlas_table
from star_impact import exclude_player
from ui_components import sample_inputs

STYLES = Path(__file__).resolve().parent / "assets" / "comparison.css"
COUNTRY_COLORS = ("#193650", "#238874")
SCENARIOS = ("All players", "After exclusion")


def compare_excluding_player(
    player_rows, country_a, country_b, surface, removed_country, player_id, *,
    min_players, min_outcomes,
):
    """Recalculate the focal groups while retaining the original cohort reference."""
    remaining = exclude_player(player_rows, removed_country, player_id)
    return country_comparison(
        remaining, country_a, country_b, surface, min_players=min_players,
        min_outcomes=min_outcomes, reference_rows=player_rows,
    )


def score_panel(row, side):
    country = escape(country_name(row["country"]))
    code = escape(row["country"])
    sample = row["sample"]
    badge = f'<span class="matchup-sample">{sample}</span>' if sample != "Meets minimum" else ""
    return f"""
        <article class="matchup-score matchup-score--{side}">
          <div class="matchup-score-meta"><span>{code}</span>{badge}</div>
          <h3>{country}</h3>
          <div class="matchup-rate">
            <strong>{rate_text(row["win_rate"])}</strong><span>Observed win rate</span>
          </div>
          <dl class="matchup-sample-stats">
            <div><dt>Active players</dt><dd>{row["active_players"]:,}</dd></div>
            <div><dt>Outcomes</dt><dd>{row["played"]:,}</dd></div>
          </dl>
        </article>
    """


def matchup_scoreboard(results, surface, ranks):
    st.html(f"""
        <section class="matchup-board" aria-label="Country comparison scoreboard"
                 style="--matchup-surface: {SURFACE_COLORS[surface]}">
          {score_panel(results.iloc[0], "a")}
          <div class="matchup-context">
            <span class="matchup-vs" aria-label="Versus">VS</span>
            <div class="matchup-scope">
              <span class="matchup-surface"><i aria-hidden="true"></i>{surface}</span>
              <span class="matchup-ranks">Jan. 6 ranks {ranks[0]}–{ranks[1]}</span>
            </div>
          </div>
          {score_panel(results.iloc[1], "b")}
        </section>
    """)


def comparison_lab(players):
    st.html(STYLES)
    page_intro(
        "Surface Comparison Lab",
        "Compare two countries’ observed results on the same court surface and within the same January 6 ranking range.",
    )
    countries = sorted(players["country"].unique(), key=country_name)
    if len(countries) < 2:
        st.info("A comparison needs at least two countries in the cohort data.")
        return

    with st.container(key="comparison-controls"):
        columns = st.columns(3)
        a = columns[0].selectbox("Country A", countries, format_func=country_label, key="matchup_a")
        b = columns[1].selectbox(
            "Country B", [country for country in countries if country != a],
            format_func=country_label, key="matchup_b",
        )
        surface = columns[2].selectbox("Surface", SURFACES, key="matchup_surface")
        with st.expander("Ranking and sample filters"):
            ranks = st.slider("January 6 ranking range", *ALL_RANKS, ALL_RANKS, key="matchup_ranks")
            min_players, min_outcomes = sample_inputs("matchup")

    scope = filter_players(players, [], [], [surface], ranks)
    minimums = {"min_players": min_players, "min_outcomes": min_outcomes}
    results, gap = country_comparison(scope, a, b, surface, **minimums)
    name_a, name_b = country_name(a), country_name(b)
    matchup_scoreboard(results, surface, ranks)
    if gap is None:
        st.info("Both groups must meet the minimum sample requirements to report an observed gap.")
    else:
        with st.container(key="comparison-result"):
            gap_column, note_column = st.columns([1, 2.1], vertical_alignment="center")
            gap_column.metric("Observed win-rate gap", gap_text(gap))
            gap_column.caption(f"{name_a} minus {name_b}")
            if abs(gap) < 0.05:
                note = f"On {surface}, the groups’ observed win rates differed by less than 0.05 percentage points."
            else:
                leader = name_a if gap > 0 else name_b
                note = f"**{leader}** recorded the higher win rate on {surface} in the selected ranking range."
            note_column.markdown(note)

    chart_slot = st.container(key="comparison-chart")
    with st.container(key="comparison-impact"):
        adjusted = comparison_impact(scope, results, gap, minimums)
    with chart_slot:
        st.subheader("Observed win rates")
        comparison_chart(results, adjusted)
        st.caption(
            "Rates summarize the opponents each group faced. Forecasting a direct matchup would require separate evidence."
        )

    with st.expander("Inspect outcomes and benchmarks"):
        show_atlas_table(results)
        if adjusted is not None:
            st.markdown("**After excluding the selected player**")
            show_atlas_table(adjusted)


def comparison_impact(scope, original, gap, minimums):
    a, b = original["country"].tolist()
    roster = scope.loc[scope["country"].isin((a, b)) & scope["played"].gt(0)].sort_values("rank")
    options = {row.player_id: (row.country, row.player) for row in roster.itertuples(index=False)}
    if not options:
        st.subheader("Star Player Impact")
        st.info("No players recorded an outcome for these countries in the selected scope.")
        return None

    intro, picker = st.columns(2, vertical_alignment="center")
    intro.subheader("Star Player Impact")
    intro.markdown("See how the comparison changes when one player’s results are removed.")
    labels = {"": "Keep all selected players"}
    labels.update({
        player_id: f"{player} · {country_label(country)}"
        for player_id, (country, player) in options.items()
    })
    selected = picker.selectbox(
        "Temporarily exclude a player", list(labels),
        format_func=labels.__getitem__, key="comparison_excluded",
    )
    if not selected:
        return None

    country, player = options[selected]
    surface = original["surface"].iloc[0]
    adjusted, adjusted_gap = compare_excluding_player(scope, a, b, surface, country, selected, **minimums)
    before = original.loc[original["country"].eq(country)].iloc[0]
    after = adjusted.loc[adjusted["country"].eq(country)].iloc[0]
    impact_countries, impact_gap = st.columns([1.55, 1], vertical_alignment="center")
    with impact_countries:
        impact_rates(before, after)
        if before["wins"]:
            st.caption(f"{player} contributed {before['wins'] - after['wins']:,} of {before['wins']:,} recorded wins.")
    with impact_gap:
        if adjusted_gap is None:
            st.info("The adjusted gap is N/A because at least one group falls below the selected minimums.")
        else:
            st.metric("Win-rate gap after exclusion", gap_text(adjusted_gap))
            if gap is not None:
                st.caption(f"Change in the gap · {gap_text(adjusted_gap - gap)}")
                if gap * adjusted_gap < 0 and min(abs(gap), abs(adjusted_gap)) >= 0.05:
                    st.write("The direction of the observed gap reverses when this player is excluded.")
    return adjusted


def impact_rates(before, after):
    country = escape(country_name(before["country"]))
    groups = []
    for label, row in zip(SCENARIOS, (before, after)):
        rate = row["win_rate"]
        progress = 0 if pd.isna(rate) else rate * 100
        sample = " · Low sample" if row["sample"] == "Low sample" else ""
        groups.append(f"""
            <div class="matchup-impact-rate">
              <span>{label}</span><strong>{rate_text(rate)}</strong>
              <div class="matchup-impact-track" aria-hidden="true"><i style="width:{progress:.3f}%"></i></div>
              <small>{row["active_players"]:,} active players · {row["played"]:,} outcomes{sample}</small>
            </div>
        """)
    st.html(f"""
        <section class="matchup-impact-profile" aria-label="{country} win rate before and after exclusion">
          <h4>{country}</h4>
          <div class="matchup-impact-rates">{"".join(groups)}</div>
        </section>
    """)


def comparison_chart(original, adjusted):
    frames = [original.assign(scenario=SCENARIOS[0])]
    if adjusted is not None:
        frames.append(adjusted.assign(scenario=SCENARIOS[1]))
    data = pd.concat(frames, ignore_index=True)
    if data["win_rate"].isna().all():
        st.info("There are no observed win rates for these countries in the selected scope.")
        return
    data["country_label"] = data["country"].map(country_label)
    data["rate_label"] = data["win_rate"].map(rate_text)
    order = original["country"].tolist()
    color = alt.Scale(domain=order, range=list(COUNTRY_COLORS))
    scale = alt.Scale(domain=[0, 1], nice=False)
    axis = alt.Axis(format="%", values=[0, .25, .5, .75, 1], labelPadding=8)
    hover = alt.selection_point(fields=["country", "scenario"], on="pointerover", clear="pointerout", empty=False)
    base = alt.Chart(data).encode(
        y=alt.Y("country:N", sort=order, title=None, axis=alt.Axis(labelPadding=10, grid=False)),
        yOffset=alt.YOffset("scenario:N", sort=list(SCENARIOS)),
        tooltip=[
            alt.Tooltip("country_label:N", title="Country"), alt.Tooltip("surface:N", title="Surface"),
            alt.Tooltip("scenario:N", title="Scenario"), alt.Tooltip("rate_label:N", title="Observed win rate"),
            alt.Tooltip("active_players:Q", title="Active players", format=",d"),
            alt.Tooltip("played:Q", title="Outcomes", format=",d"),
            alt.Tooltip("wins:Q", title="Wins", format=",d"), alt.Tooltip("losses:Q", title="Losses", format=",d"),
            alt.Tooltip("sample:N", title="Sample status"),
        ],
    )
    tracks = base.mark_bar(size=11, cornerRadius=5).encode(
        x=alt.X(datum=1, scale=scale, axis=axis, title=None), x2=alt.X2(datum=0),
        color=alt.condition(hover, alt.value("#DCE7E8"), alt.value("#EEF1ED")),
    ).add_params(hover)
    valid = base.transform_filter("isValid(datum.win_rate)").encode(
        x=alt.X("win_rate:Q", scale=scale, axis=axis, title=None),
    )
    bars = valid.mark_bar(size=11, cornerRadiusEnd=5).encode(
        x2=alt.X2(datum=0), color=alt.Color("country:N", scale=color, legend=None),
        opacity=alt.condition(
            "datum.scenario === 'All players' && datum.sample === 'Meets minimum'",
            alt.value(0.9), alt.value(0.24),
        ),
    )
    points = valid.mark_point(filled=True, strokeWidth=2.2, opacity=1).encode(
        stroke=alt.Stroke("country:N", scale=color, legend=None),
        fill=alt.condition(
            "datum.sample === 'Meets minimum'",
            alt.Fill("country:N", scale=color, legend=None), alt.value("#FFFFFF"),
        ),
        size=alt.condition(hover, alt.value(160), alt.value(104)),
        shape=alt.Shape(
            "scenario:N", scale=alt.Scale(domain=list(SCENARIOS), range=["circle", "diamond"]), legend=None,
        ),
    )
    missing = base.transform_filter("!isValid(datum.win_rate)").mark_text(
        align="left", dx=8, fontSize=11, fontWeight=600, color="#526579",
    ).encode(x=alt.X(datum=0, scale=scale, axis=axis, title=None), text=alt.value("No outcomes"))
    layers = [tracks, bars]
    cohort_rate = original["cohort_rate"].iloc[0]
    if pd.notna(cohort_rate):
        layers.append(alt.Chart(original.head(1)).mark_rule(
            color="#68798A", strokeWidth=1.5, strokeDash=[4, 4],
        ).encode(
            x=alt.X("cohort_rate:Q", scale=scale, axis=axis, title=None),
            tooltip=[
                alt.Tooltip("cohort_rate:Q", title="Cohort benchmark", format=".1%"),
                alt.Tooltip("cohort_outcomes:Q", title="Cohort outcomes", format=",d"),
            ],
        ))
    chart = alt.layer(*layers, points, missing).properties(
        height=170 if adjusted is not None else 112,
        description="Observed country win rates from 0 to 100 percent, with the selected-rank cohort benchmark.",
    ).configure(background="#FFFFFF").configure_view(stroke=None).configure_axis(
        domain=False, ticks=False, gridColor="#EDF0F0", labelColor="#526579",
        labelFont="DM Sans", labelFontSize=12,
    )
    st.altair_chart(chart, width="stretch", theme=None)
    scenario_key = "" if adjusted is None else """
        <span><i class="matchup-key-circle" aria-hidden="true"></i>All players</span>
        <span><i class="matchup-key-diamond" aria-hidden="true"></i>After exclusion</span>
    """
    st.html(f"""
        <div class="matchup-chart-key">
          <span><i class="matchup-key-line" aria-hidden="true"></i>Cohort benchmark {rate_text(cohort_rate)}</span>
          {scenario_key}
          <span><i class="matchup-key-open" aria-hidden="true"></i>Low sample</span>
        </div>
    """)
    if adjusted is not None:
        st.caption("The cohort benchmark includes all players in the selected ranking range, including the excluded player.")
