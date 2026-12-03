"""Rank-stratified research and the study's documented methods."""

from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from analytics import (
    RANK_BANDS, SURFACES, country_surface_results, filter_players, mark_samples, rank_band_evidence,
)
from country_names import country_label, country_name
from design import page_intro
from research_ui import (
    DISCOVER_MIN_OUTCOMES, DISCOVER_MIN_PLAYERS, MIN_OUTCOMES, MIN_PLAYERS, RESEARCH_QUESTION, SURFACE_COLORS,
    findings_conclusion, flat_table, gap_text, rate_text, surface_key,
)
from ui_components import sample_inputs

SOURCE_REVISION = (
    "https://github.com/Luisferrr29/atp-performance-analytics/blob/"
    "d811e48138e2bc1802e6406bbca1164005d8ffab"
)
GAP_TOLERANCE = 1e-9
STYLESHEET = Path(__file__).resolve().parent / "assets" / "research_methods.css"


def rank_direction(evidence):
    """Describe the direction across supported rank bands."""
    eligible = evidence.loc[evidence["sample"].eq("Meets minimum")]
    if len(eligible) < 2:
        return "At least two rank bands must meet both minimums to assess whether the direction persists."

    gaps = eligible["advantage_pp"]
    above = gaps.gt(GAP_TOLERANCE)
    below = gaps.lt(-GAP_TOLERANCE)
    if above.any() and below.any():
        high_bands = " and ".join(eligible.loc[above, "band"])
        low_bands = " and ".join(eligible.loc[below, "band"])
        return f"The gap reverses across eligible bands. The country is above its benchmark in {high_bands} and below it in {low_bands}."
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
    st.html(STYLESHEET)
    page_intro(
        "Research Lab",
        "Compare national results within similar rankings, then see how much they depend on individual players.",
    )
    with st.container(key="rank-controls"):
        selectors = st.columns(2)
        country = selectors[0].selectbox(
            "Country", sorted(players["country"].unique(), key=country_name),
            format_func=country_label, key="research_country",
        )
        surface = selectors[1].selectbox("Surface", SURFACES, key="research_surface")
        with st.expander("Sample requirements"):
            st.caption(
                f"Splitting outcomes by rank leaves smaller samples, so exploratory bands start at {MIN_PLAYERS} "
                f"active players and {MIN_OUTCOMES} outcomes. Sensitivity ranges also require at least three "
                "active country players and enough outcomes after every removal."
            )
            min_players, min_outcomes = sample_inputs("research")

    evidence = rank_band_evidence(
        players, country, surface, min_players=min_players, min_outcomes=min_outcomes,
    )
    eligible_bands = evidence["sample"].eq("Meets minimum")
    count = int(eligible_bands.sum())
    show_rank_story(evidence, country, surface, count)
    if count < 2:
        st.info(rank_direction(evidence))

    with st.container(key="rank-chart"):
        st.subheader("Win-rate gaps by rank")
        st.caption("Compare each country rate with the cohort rate for the same surface and ranking band.")
        if count:
            rank_chart(evidence.loc[eligible_bands], surface)
        show_rank_cards(evidence)
        st.caption(f"A band qualifies with at least {min_players} active players and {min_outcomes} outcomes.")

    st.html("""
        <aside class="editorial-limits" aria-label="How far this evidence goes">
            <h3>How far this evidence goes</h3>
            <p>Ranking bands narrow the comparison. Tournament coverage, opponents, and differences
            between players inside each band can still influence the observed gaps.</p>
            <p>Sensitivity tests show how the result changes when individual players are removed.
            Statistical confidence would require a separate model for sampling uncertainty.</p>
        </aside>
    """)

    with st.expander("Inspect rank-band data and benchmarks"):
        flat_table(evidence, {
            "band": "January 6 rank band", "active_players": "Country players", "played": "Country outcomes",
            "cohort_outcomes": "Cohort outcomes", "win_rate": "Country win %", "cohort_rate": "Cohort win %",
            "advantage_pp": "Advantage", "sensitivity_low": "Sensitivity low",
            "sensitivity_high": "Sensitivity high", "sample": "Sample",
        }, rates=["win_rate", "cohort_rate"], gaps=["advantage_pp", "sensitivity_low", "sensitivity_high"])
        st.markdown(
            "The benchmark includes all cohort outcomes in the selected surface and ranking band, including "
            "the selected country's. Each sensitivity estimate removes one focal-country player from both rates. "
            "A range requires at least three active country players and enough outcomes after every removal."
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


def show_rank_story(evidence, country, surface, count):
    if count >= 2:
        pattern = rank_direction(evidence)
    elif count == 1:
        band = evidence.loc[evidence["sample"].eq("Meets minimum"), "band"].iloc[0]
        pattern = f"Only {band} meets both sample minimums."
    else:
        pattern = "No ranking bands meet both sample minimums."
    sensitivity = sensitivity_summary(evidence)
    st.html(f"""
        <div class="rank-story" style="--rank-surface:{SURFACE_COLORS[surface]}">
            <section class="rank-story-main" aria-label="Main observed pattern">
                <p class="editorial-kicker">Main observed pattern</p>
                <h2>{escape(country_name(country))} on {escape(surface)}</h2>
                <p>{escape(pattern)}</p>
            </section>
            <section class="rank-story-sensitivity" aria-label="Player sensitivity">
                <p class="editorial-kicker">Player sensitivity</p>
                <h3>Would removing one player change the result?</h3>
                <p>{escape(sensitivity)}</p>
                <strong>{count} of {len(RANK_BANDS)} bands meet minimums</strong>
            </section>
        </div>
    """)


def show_rank_cards(evidence):
    cards = []
    for point in evidence.itertuples(index=False):
        eligible = point.sample == "Meets minimum"
        value = gap_text(point.advantage_pp) if eligible else point.sample
        benchmarks = (
            f"{rate_text(point.win_rate)} country · {rate_text(point.cohort_rate)} cohort"
            if eligible else f"{rate_text(point.win_rate)} observed win rate"
        )
        cards.append(f"""
            <li class="rank-band-card" data-qualified="{str(eligible).lower()}">
                <h4>{escape(point.band)}</h4>
                <strong>{escape(value)}</strong>
                <span>{point.active_players:,} players · {point.played:,} outcomes</span>
                <span>{benchmarks}</span>
            </li>
        """)
    st.html(f'<ul class="rank-band-grid" aria-label="Evidence by ranking band">{"".join(cards)}</ul>')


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
        title="Advantage (pp)", tickCount=5, grid=True, labelFontSize=11, titleFontSize=12,
        labelColor="#47596A", titleColor="#17283A", gridColor="#E7EBED", domain=False,
    )
    base = alt.Chart(data).encode(
        y=alt.Y("band:N", title=None, scale=alt.Scale(domain=list(RANK_BANDS)),
                axis=alt.Axis(ticks=False, domain=False, labelPadding=8, labelLimit=84,
                              labelFontSize=11, labelColor="#47596A")),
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
        color="#68798A", strokeWidth=5, opacity=0.72, strokeCap="round",
    ).encode(x=alt.X("sensitivity_low:Q", scale=scale, axis=axis), x2="sensitivity_high:Q")
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(
        color="#193650", strokeDash=[4, 4], strokeWidth=1.25,
    ).encode(x=alt.X("zero:Q", scale=scale, axis=axis))
    chart = (zero + intervals + points).properties(height=153).configure_view(stroke=None)
    st.altair_chart(chart, width="stretch")
    st.caption(
        "Points show observed gaps. Lines show the range after dropping one player at a time. "
        "Confidence intervals answer a separate question about sampling uncertainty."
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
    st.html(STYLESHEET)
    page_intro(
        "Methodology and data sources",
        "Follow the study from the January 6 ranking snapshot to the limits of its conclusions.",
    )

    st.html(f"""
        <section class="method-question" aria-labelledby="method-question-heading">
            <p class="editorial-kicker">Research question</p>
            <h2 id="method-question-heading">{escape(RESEARCH_QUESTION)}</h2>
            <p>The study examines whether gaps vary by surface and persist within similar baseline ranking bands.</p>
        </section>
    """)

    st.subheader("Data sources")
    st.html(f"""
        <div class="method-source-grid">
            <article class="method-card">
                <h3>Ranking and match records</h3>
                <p>The study combines the January 6 ranking snapshot with results from selected tournaments.
                The repository records the study's input scope. The project documentation has no public
                source links for the original ranking export or raw match files.</p>
                <a href="{SOURCE_REVISION}/README.md" target="_blank" rel="noopener noreferrer">Study documentation</a>
            </article>
            <article class="method-card">
                <h3>PostgreSQL views</h3>
                <p>The app reads player and country totals by surface from the project's two Supabase views.
                The committed queries describe the exact fields used.</p>
                <a href="{SOURCE_REVISION}/database.py#L8-L21" target="_blank" rel="noopener noreferrer">Read-only query definitions</a>
            </article>
        </div>
    """)

    st.subheader("Fixed cohort")
    st.html("""
        <section class="method-cohort">
            <p class="method-date"><strong>January 6, 2025</strong><span>Ranking snapshot</span></p>
            <p><strong>100</strong><span>ATP cohort places</span></p>
            <p><strong>12</strong><span>Selected tournaments</span></p>
            <p><strong>1,076</strong><span>Match records</span></p>
            <p><strong>214</strong><span>Tournament participants</span></p>
        </section>
    """)
    st.caption(
        "The first 100 players in the ranking snapshot define the cohort. Each played match can contribute one "
        "outcome per cohort player. Matches against other players are included and walkovers are excluded."
    )

    st.subheader("Data engineering")
    st.html("""
        <ol class="method-flow" aria-label="How study data becomes on-screen evidence">
            <li><h3>Fix the cohort</h3><p>Use the January 6 ranking and selected match results.</p></li>
            <li><h3>Summarize outcomes</h3><p>Separate wins and losses by player, country, and surface.</p></li>
            <li><h3>Read the views</h3><p>Load both aggregates together in a read-only transaction.</p></li>
            <li><h3>Compare rates</h3><p>Apply the selected sample and calculate weighted comparisons.</p></li>
        </ol>
    """)
    surface_key()
    st.caption(
        "Faster Hard and Slower Hard are project-defined categories taken from the stored surface labels. The "
        "documented materials do not specify tournament assignments, speed measurements, or a numerical cutoff."
    )
    with st.expander("View fields and validation"):
        st.markdown(
            "- `public.atp_top100_surface_stats` supplies player IDs, baseline ranks, country codes, wins, and losses by surface.\n"
            "- `public.atp_nationality_surface_stats` supplies country wins and losses by surface."
        )
        st.write(
            "Country totals are checked against the player view and recomputed from player rows if they differ "
            "or a rank filter is active. Query results are cached for five minutes."
        )

    st.subheader("Statistical measures")
    st.html("""
        <div class="method-measure-grid">
            <article class="method-card">
                <h3>Win percentage</h3>
                <p>Total wins divided by total wins and losses. Pool outcomes before calculating group rates.</p>
            </article>
            <article class="method-card">
                <h3>Surface advantage</h3>
                <p>The gap from the same-surface cohort rate in percentage points, within the same rank scope.</p>
            </article>
            <article class="method-card">
                <h3>Player sensitivity</h3>
                <p>Repeat the comparison after removing each player in turn and report the range of resulting gaps.</p>
            </article>
        </div>
    """)
    st.caption(
        f"Discover highlights groups with at least {DISCOVER_MIN_PLAYERS} active players and {DISCOVER_MIN_OUTCOMES} "
        f"outcomes by default to avoid emphasizing thin samples. Surface Atlas, Country DNA, and Research Lab "
        f"default to {MIN_PLAYERS} active players and {MIN_OUTCOMES} outcomes for finer exploratory comparisons. "
        "These display safeguards govern which results the dashboard emphasizes."
    )
    with st.expander("Measures and sample safeguards"):
        st.markdown(
            "- **Zero outcomes** produce N/A. An active player has at least one outcome in the selected group. "
            "The cohort benchmark includes the focal group.\n"
            "- **Research Lab sensitivity** uses qualifying bands with at least three active focal players. "
            "The selected outcome minimum applies after each single-player removal. Each removal recalculates "
            "the country and cohort rates within the same rank band.\n"
            "- **Country DNA exclusions** display an adjusted rate when the remaining sample meets the selected "
            "player and outcome minimums. The rate change requires both scenarios to qualify.\n"
            "- **Win share** divides the selected player's wins by the country's original total wins. The rate "
            "change subtracts the original win percentage from the rate after removal.\n"
            "- **Specialization spread** is the highest minus lowest surface advantage across at least two eligible surfaces.\n"
            "- **Confidence intervals** address sampling uncertainty under statistical assumptions. Here the "
            "sensitivity range shows how the result changes when an observed player is left out."
        )

    st.subheader("Limitations")
    st.html("""
        <section class="editorial-limits method-limitations">
            <ul>
                <li><strong>Unequal samples and tournament coverage.</strong> Participation, opponents, and the
                selected events can affect country comparisons. Rankings can still vary within a band.</li>
                <li><strong>Related outcomes.</strong> A player can contribute several results and two results
                can come from the same match. The aggregate views cannot separate those dependencies.</li>
                <li><strong>Sporting nationality.</strong> The country code reflects the player's sporting nationality
                in the study data. Birthplace, upbringing, and training location require separate evidence.</li>
            </ul>
        </section>
    """)
    st.caption(
        "Statistical background on observational comparisons and confounding. "
        "[OpenIntro Statistics, Observational studies]"
        "(https://github.com/OpenIntroStat/openintro-statistics/blob/master/ch_intro_to_data/TeX/ch_intro_to_data.tex#L1048-L1087)"
    )

    with st.container(key="method-conclusion"):
        st.subheader("Research Conclusion")
        st.write(study_observations(players, nationalities))
        st.write(
            "The observed gaps describe associations between sporting nationality and surface performance in the selected "
            "events. Rank-band comparisons show whether those gaps persist among broadly similar baseline ranks. "
            "Star Player Impact shows how sensitive a country's pooled win rate is to the results of one player."
        )
        st.write(
            "Tournament selection, opponent mix, and ranking differences within bands can still shape these patterns. "
            "Causal claims would require a study design that addresses those differences."
        )
