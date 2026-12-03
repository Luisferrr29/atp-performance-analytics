"""Descriptive comparisons of two countries in the same rank and surface scope."""

from math import isclose

import altair as alt
import pandas as pd
import streamlit as st

from analytics import SURFACES, country_comparison, filter_players
from country_names import country_label, country_name
from research_ui import ALL_RANKS, gap_text, rate_text, show_atlas_table
from star_impact import exclude_player
from ui_components import sample_inputs

COUNTRY_COLORS = ("#176f68", "#a9573e")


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


def comparison_lab(players):
    st.header("Surface Comparison Lab")
    st.caption("Compare two countries’ recorded results on the same surface and within the same January 6 rank range.")
    countries = sorted(players["country"].unique(), key=country_name)
    if len(countries) < 2:
        st.info("A comparison needs at least two countries in the cohort data.")
        return

    with st.container(border=True, key="comparison-controls"):
        columns = st.columns(3)
        a = columns[0].selectbox("Country A", countries, format_func=country_label, key="matchup_a")
        b = columns[1].selectbox(
            "Country B", [country for country in countries if country != a],
            format_func=country_label, key="matchup_b",
        )
        surface = columns[2].selectbox("Surface", SURFACES, key="matchup_surface")
        ranks = st.slider("January 6 ranking range", *ALL_RANKS, ALL_RANKS, key="matchup_ranks")
        with st.expander("Sample requirements"):
            min_players, min_outcomes = sample_inputs("matchup")

    scope = filter_players(players, [], [], [surface], ranks)
    minimums = {"min_players": min_players, "min_outcomes": min_outcomes}
    results, gap = country_comparison(scope, a, b, surface, **minimums)
    name_a, name_b = country_name(a), country_name(b)
    if gap is None:
        st.info("Both groups must meet the minimum sample requirements to report an observed gap.")
    else:
        with st.container(border=True, key="comparison-result"):
            st.metric(f"Win-rate gap · {name_a} minus {name_b}", gap_text(gap))
            rate_a, rate_b = results["win_rate"].map(rate_text)
            evidence = (
                f"{name_a} won **{rate_a}** of {results.iloc[0]['played']:,} outcomes. "
                f"{name_b} won **{rate_b}** of {results.iloc[1]['played']:,}."
            )
            if isclose(gap, 0, abs_tol=0.05):
                st.markdown(f"{evidence} The observed gap was under 0.05 percentage points.")
            else:
                leader = name_a if gap > 0 else name_b
                st.markdown(f"{evidence} **{leader}** had the higher observed win rate.")

    adjusted = None
    with st.container(border=True, key="comparison-impact"):
        st.subheader("Star Player Impact")
        roster = scope.loc[scope["country"].isin((a, b)) & scope["played"].gt(0)].sort_values("rank")
        options = {
            row.player_id: (row.country, row.player)
            for row in roster.itertuples(index=False)
        }
        if options:
            labels = {"": "Keep all selected players"}
            labels.update({
                player_id: f"{name} · {country_label(country)}"
                for player_id, (country, name) in options.items()
            })
            selected = st.selectbox(
                "Temporarily exclude a player", list(labels),
                format_func=labels.__getitem__, key="comparison_excluded",
            )
            if selected:
                country, name = options[selected]
                adjusted, adjusted_gap = compare_excluding_player(scope, a, b, surface, country, selected, **minimums)
                row = adjusted.loc[adjusted["country"].eq(country)].iloc[0]
                st.caption(
                    f"After excluding {name}, {country_name(country)} has {row['active_players']} active players "
                    f"and {row['played']:,} outcomes. The original cohort benchmark stays fixed."
                )
                if adjusted_gap is None:
                    st.info("The adjusted gap is N/A because at least one group falls below the selected minimums.")
                else:
                    st.metric("Win-rate gap after exclusion", gap_text(adjusted_gap))
                    if gap is not None:
                        st.caption(f"Change in the gap ({name_a} minus {name_b}) · {gap_text(adjusted_gap - gap)}.")
                        if gap * adjusted_gap < 0 and min(abs(gap), abs(adjusted_gap)) >= 0.05:
                            st.write("The direction of the observed gap reverses when this player is excluded.")
        else:
            st.info("No players recorded an outcome for these countries in the selected scope.")

    comparison_chart(results, adjusted)
    with st.expander("Inspect outcomes and benchmarks", expanded=True):
        show_atlas_table(results)
        if adjusted is not None:
            st.markdown("**After excluding the selected player**")
            show_atlas_table(adjusted)
    st.caption(
        "These are historical win rates against the opponents each group faced. A direct matchup forecast "
        "would require separate evidence about the players, opponents, and conditions."
    )


def comparison_chart(original, adjusted):
    frames = [original.assign(scenario="All players")]
    if adjusted is not None:
        frames.append(adjusted.assign(scenario="After exclusion"))
    data = pd.concat(frames, ignore_index=True)
    data["country_label"] = data["country"].map(country_label)
    data["rate_label"] = data["win_rate"].map(rate_text)
    if data["win_rate"].isna().all():
        return
    order = original["country"].map(country_label).tolist()
    chart = alt.Chart(data).mark_point(size=138, strokeWidth=2.3, filled=True).encode(
        x=alt.X(
            "win_rate:Q", title="Observed win percentage", scale=alt.Scale(domain=[0, 1]),
            axis=alt.Axis(format="%", values=[0, .25, .5, .75, 1]),
        ),
        y=alt.Y("country_label:N", sort=order, title=None, axis=alt.Axis(labelLimit=115)),
        yOffset=alt.YOffset("scenario:N", sort=["All players", "After exclusion"]),
        color=alt.Color(
            "country_label:N", scale=alt.Scale(domain=order, range=list(COUNTRY_COLORS)), legend=None,
        ),
        shape=alt.Shape(
            "scenario:N", title=None, scale=alt.Scale(domain=["All players", "After exclusion"], range=["circle", "diamond"]),
            legend=alt.Legend(orient="bottom") if adjusted is not None else None,
        ),
        fillOpacity=alt.condition("datum.sample === 'Meets minimum'", alt.value(0.85), alt.value(0)),
        tooltip=[
            alt.Tooltip("country_label:N", title="Country"), alt.Tooltip("scenario:N", title="Scenario"),
            alt.Tooltip("rate_label:N", title="Win percentage"), alt.Tooltip("active_players:Q", title="Active players"),
            alt.Tooltip("played:Q", title="Outcomes"), alt.Tooltip("sample:N", title="Sample"),
        ],
    )
    cohort_rate = original["cohort_rate"].iloc[0]
    if pd.notna(cohort_rate):
        baseline = alt.Chart(original.head(1)).mark_rule(
            color="#61788d", strokeWidth=1.6, strokeDash=[4, 4],
        ).encode(x="cohort_rate:Q")
        chart = baseline + chart
    st.altair_chart(chart.properties(height=124), width="stretch")
    st.caption(f"Dashed line marks the cohort benchmark ({rate_text(cohort_rate)}). Hollow markers indicate low samples.")
