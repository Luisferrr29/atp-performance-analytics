"""Rank-stratified research and the study's documented methods."""

import altair as alt
import pandas as pd
import streamlit as st

from analytics import (
    RANK_BANDS, SURFACES, country_surface_results, filter_players, mark_samples, rank_band_evidence,
)
from country_names import country_label, country_name
from research_ui import (
    DISCOVER_MIN_OUTCOMES, DISCOVER_MIN_PLAYERS, RESEARCH_QUESTION, SURFACE_COLORS,
    findings_conclusion, flat_table, gap_text, surface_key,
)
from ui_components import sample_inputs

SOURCE_REVISION = (
    "https://github.com/Luisferrr29/atp-performance-analytics/blob/"
    "d811e48138e2bc1802e6406bbca1164005d8ffab"
)
GAP_TOLERANCE = 1e-9


def rank_direction(evidence):
    """Describe the direction across supported rank bands."""
    eligible = evidence.loc[evidence["sample"].eq("Meets minimum")]
    if len(eligible) < 2:
        return "At least two rank bands must meet both minimums to assess whether the direction persists."

    gaps = eligible["advantage_pp"]
    above = gaps.gt(GAP_TOLERANCE)
    below = gaps.lt(-GAP_TOLERANCE)
    if above.any() and below.any():
        high_bands = ", ".join(eligible.loc[above, "band"])
        low_bands = ", ".join(eligible.loc[below, "band"])
        return f"The direction reverses across eligible bands. The country is above the cohort in {high_bands} and below it in {low_bands}."
    if above.all() or below.all():
        direction = "above" if above.all() else "below"
        return f"The country stays {direction} the cohort benchmark in all {len(gaps)} eligible bands."
    if above.any() or below.any():
        direction = "above" if above.any() else "below"
        return f"The country is {direction} the cohort benchmark in some eligible bands and level with it in others."
    return "The country and cohort win percentages are level in every eligible band."


def sensitivity_summary(evidence):
    """Compare the sign of each feasible leave-one-out estimate with the observed sign."""
    measured = evidence.loc[
        evidence["sample"].eq("Meets minimum")
        & evidence["sensitivity_low"].notna()
        & evidence["sensitivity_high"].notna()
    ]
    if measured.empty:
        return "The available samples do not support a leave-one-player-out range in any band."

    gaps = measured["advantage_pp"]
    lower = measured["sensitivity_low"]
    upper = measured["sensitivity_high"]
    positive = gaps.gt(GAP_TOLERANCE)
    negative = gaps.lt(-GAP_TOLERANCE)
    changes_sign = (
        (positive & lower.lt(-GAP_TOLERANCE))
        | (negative & upper.gt(GAP_TOLERANCE))
        | (~(positive | negative) & (lower.lt(-GAP_TOLERANCE) | upper.gt(GAP_TOLERANCE)))
    )
    if changes_sign.any():
        bands = ", ".join(measured.loc[changes_sign, "band"])
        return f"Removing one player can change the direction of the observed gap in {bands}."
    reaches_parity = (positive & lower.le(GAP_TOLERANCE)) | (negative & upper.ge(-GAP_TOLERANCE))
    if reaches_parity.any():
        bands = ", ".join(measured.loc[reaches_parity, "band"])
        return f"Removing one player can bring the country and cohort to parity in {bands}."
    return f"The direction holds under every tested removal in {len(measured)} band{'s' if len(measured) != 1 else ''} with sufficient evidence."


def research_lab(players):
    st.header("Research Lab")
    st.caption("Compare a country with the cohort within three January 6 ranking bands.")
    selectors = st.columns(2)
    country = selectors[0].selectbox(
        "Country", sorted(players["country"].unique(), key=country_name),
        format_func=country_label, key="research_country",
    )
    surface = selectors[1].selectbox("Surface", SURFACES, key="research_surface")
    with st.expander("Sample requirements"):
        min_players, min_outcomes = sample_inputs("research")

    evidence = rank_band_evidence(
        players, country, surface, min_players=min_players, min_outcomes=min_outcomes,
    )
    eligible_bands = evidence["sample"].eq("Meets minimum")
    count = int(eligible_bands.sum())
    with st.container(border=True, key="rank-evidence"):
        st.subheader(f"{country_label(country)} on {surface}")
        if count < 2:
            st.info(rank_direction(evidence))
        else:
            st.markdown(f"**Direction across ranks.** {rank_direction(evidence)}")
        st.markdown(f"**Player sensitivity.** {sensitivity_summary(evidence)}")
        st.caption(
            f"{count} of {len(RANK_BANDS)} bands meet the minimum of {min_players} active players "
            f"and {min_outcomes} outcomes. Each comparison uses the same surface and rank band."
        )

    if count:
        rank_chart(evidence.loc[eligible_bands], surface)
    flat_table(evidence, {
        "band": "January 6 rank band", "active_players": "Country players", "played": "Country outcomes",
        "cohort_outcomes": "Cohort outcomes", "win_rate": "Country win %", "cohort_rate": "Cohort win %",
        "advantage_pp": "Advantage", "sensitivity_low": "Sensitivity low",
        "sensitivity_high": "Sensitivity high", "sample": "Sample",
    }, rates=["win_rate", "cohort_rate"], gaps=["advantage_pp", "sensitivity_low", "sensitivity_high"])

    with st.expander("How to interpret these comparisons"):
        st.markdown(
            "The benchmark includes all cohort outcomes within the selected surface and rank band, including this "
            "country's outcomes. Rank stratification narrows the ranking comparison. Tournament selection, opponents, "
            "and player mix can still contribute to the observed gaps."
        )
        st.markdown(
            "**Sensitivity ranges measure dependence on individual players.** For each focal-country player in turn, "
            "the calculation removes that player's outcomes from both the country and cohort rates. A range requires "
            "at least three active country players and the outcome minimum after every removal. A confidence interval "
            "would address sampling uncertainty under a statistical model. These ranges answer a different question."
        )

    with st.expander("Inspect players behind a rank band"):
        band = st.selectbox("Rank band", list(RANK_BANDS), key="research_band")
        full_band = st.checkbox("Include every country in the benchmark")
        sample = filter_players(players, [], [] if full_band else [country], [surface], RANK_BANDS[band])
        if sample.empty:
            st.info("No player records match this surface and rank band.")
        else:
            listed = sample.assign(country=sample["country"].map(country_label)).sort_values("rank")
            flat_table(listed, {
                "rank": "Jan 6 rank", "player": "Player", "country": "Country", "wins": "Wins",
                "losses": "Losses", "played": "Outcomes", "win_rate": "Win %",
            }, rates=["win_rate"])


def rank_chart(frame, surface):
    data = frame.assign(
        gap_label=frame["advantage_pp"].map(gap_text),
        low_label=frame["sensitivity_low"].map(gap_text),
        high_label=frame["sensitivity_high"].map(gap_text),
    )
    spread = data[["advantage_pp", "sensitivity_low", "sensitivity_high"]].abs().max().max()
    extent = min(100, max(5, spread * 1.18))
    scale = alt.Scale(domain=[-extent, extent], nice=False)
    axis = alt.Axis(
        title="Advantage (percentage points)", tickCount=5, grid=True,
        labelColor="#40566c", titleColor="#14283d", gridColor="#e7ebef", domain=False,
    )
    base = alt.Chart(data).encode(
        y=alt.Y("band:N", title=None, scale=alt.Scale(domain=list(RANK_BANDS)),
                axis=alt.Axis(ticks=False, domain=False, labelPadding=8, labelColor="#40566c")),
        tooltip=[
            alt.Tooltip("band:N", title="Rank band"), alt.Tooltip("gap_label:N", title="Observed advantage"),
            alt.Tooltip("active_players:Q", title="Active country players"),
            alt.Tooltip("played:Q", title="Country outcomes"),
            alt.Tooltip("cohort_outcomes:Q", title="Cohort outcomes"),
            alt.Tooltip("low_label:N", title="Sensitivity low"), alt.Tooltip("high_label:N", title="Sensitivity high"),
        ],
    )
    points = base.mark_circle(color=SURFACE_COLORS[surface], size=125, opacity=1).encode(
        x=alt.X("advantage_pp:Q", scale=scale, axis=axis),
    )
    intervals = base.transform_filter("isValid(datum.sensitivity_low)").mark_rule(
        color="#6f8294", strokeWidth=4, opacity=0.85, strokeCap="round",
    ).encode(x=alt.X("sensitivity_low:Q", scale=scale, axis=axis), x2="sensitivity_high:Q")
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(
        color="#435b71", strokeDash=[4, 4], strokeWidth=1.25,
    ).encode(x=alt.X("zero:Q", scale=scale, axis=axis))
    chart = (zero + intervals + points).properties(height=145).configure_view(stroke=None)
    st.altair_chart(chart, width="stretch")
    st.caption(
        "Points show observed gaps. Lines show sensitivity to dropping one player. "
        "Confidence intervals would require a separate model for sampling uncertainty."
    )


def study_observations(players, nationalities):
    if players is None or players.empty:
        return "Connect the study data to summarize the eligible country–surface comparisons."
    frame, _ = country_surface_results(players, nationalities)
    evidence = mark_samples(frame, min_players=DISCOVER_MIN_PLAYERS, min_outcomes=DISCOVER_MIN_OUTCOMES)
    return (
        f"{findings_conclusion(evidence)} The minimum per comparison is {DISCOVER_MIN_PLAYERS} active players "
        f"and {DISCOVER_MIN_OUTCOMES} outcomes."
    )


def methodology(players=None, nationalities=None):
    st.header("Methodology and data sources")
    st.markdown(f"**Research question.** {RESEARCH_QUESTION} The study examines whether such gaps vary by surface and persist within similar baseline ranking bands.")

    with st.container(border=True, key="research-conclusion"):
        st.subheader("Research Conclusion")
        st.write(study_observations(players, nationalities))
        st.markdown(
            "**Player concentration.** Players with many outcomes can have a large influence on the pooled country "
            "rate. Star Player Impact shows how that rate changes when one player is removed. A player's share of "
            "wins describes their contribution to the numerator, while the rate change reflects both wins and outcomes.\n\n"
            "**Baseline ranking.** Countries have different distributions of baseline rankings. Within-band "
            "comparisons narrow that difference. Other differences can persist inside each band.\n\n"
            "**Interpretation.** The results describe associations in a selected tournament sample. Unequal sample "
            "sizes and tournament coverage limit comparisons. Nationality is the code recorded in the study. "
            "Birthplace, upbringing, and training location require separate evidence. Causal claims require a different research design."
        )

    population, counting = st.columns(2)
    with population:
        with st.container(border=True):
            st.subheader("Study population")
            st.markdown(
                "The study covers 1,076 match records across 12 selected ATP tournaments and "
                "214 participants. The analytical cohort is the ATP Top 100 as of January 6, 2025."
            )
    with counting:
        with st.container(border=True):
            st.subheader("Counting outcomes")
            st.markdown(
                "Each eligible player contributes a win or a loss per played match. A match between two "
                "cohort players contributes two outcomes. Matches against other players are included and walkovers are excluded."
            )

    st.subheader("Surface classification")
    surface_key()
    st.markdown(
        "**Faster Hard** and **Slower Hard** are two project-defined strata of hard-court events. The app reads "
        "the stored `surface_category` value in the PostgreSQL views. Clay and Grass are retained as separate "
        "categories. The documented materials do not specify tournament assignments, speed measurements, or "
        "a numerical cutoff for the hard-court split."
    )

    st.subheader("Data sources")
    st.markdown(
        "The study uses the January 6 ranking snapshot and selected tournament results. The repository documents "
        "the study inputs and view schema. Public links to the underlying ranking export and raw match records "
        f"are unavailable in those materials. [Study documentation]({SOURCE_REVISION}/README.md)."
    )
    st.markdown(
        "The application reads the project's Supabase views in a read-only PostgreSQL transaction "
        "and caches the results for five minutes. It reconciles country counts against the player view and "
        "recomputes them from player rows when the aggregates differ or a rank filter is applied. "
        f"[View the read-only query definitions]({SOURCE_REVISION}/database.py#L8-L21)."
    )
    st.markdown(
        "- `public.atp_top100_surface_stats` supplies player IDs, baseline ranks, country codes, wins, and losses by surface.\n"
        "- `public.atp_nationality_surface_stats` supplies country wins and losses by surface."
    )

    with st.expander("Measures and sample safeguards"):
        st.markdown(
            "- **Win percentage** divides total wins by wins plus losses. A group with no outcomes shows N/A.\n"
            "- **Surface advantage** is the group rate minus the weighted cohort rate for the same surface "
            "and rank scope, in percentage points. The cohort includes the focal group.\n"
            "- **Active players** counts distinct players with at least one outcome in the group. "
            f"Discover defaults to {DISCOVER_MIN_PLAYERS} players and {DISCOVER_MIN_OUTCOMES} outcomes per finding. "
            "Filters and thresholds govern which comparisons are highlighted.\n"
            "- **Specialization spread** is the highest minus lowest surface advantage across at least two eligible surfaces.\n"
            "- **Sensitivity range** recomputes a descriptive gap after each one-player removal. It measures "
            "dependence on particular players. A statistical confidence interval would address sampling uncertainty. "
            "Repeated outcomes from a player and opposing outcomes from the same match can be dependent."
        )
