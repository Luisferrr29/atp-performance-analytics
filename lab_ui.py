"""Country profiles, player comparisons, and descriptive research tools."""

import altair as alt
import pandas as pd
import streamlit as st

from analytics import (
    RANK_BANDS,
    SURFACES,
    country_comparison,
    country_surface_results,
    filter_players,
    mark_samples,
    outcome_summary,
    player_surface_results,
    rank_band_evidence,
    specialization_range,
    summarize,
)
from research_ui import (
    ALL_RANKS, MIN_OUTCOMES, MIN_PLAYERS, SURFACE_COLORS, flat_table, gap_text, rate_text, show_atlas_table,
)


def sample_inputs(key):
    cols = st.columns(2)
    return (
        cols[0].number_input("Minimum active players", min_value=1, value=MIN_PLAYERS, key=f"{key}_players"),
        cols[1].number_input("Minimum outcomes", min_value=1, value=MIN_OUTCOMES, key=f"{key}_outcomes"),
    )


def country_dna(players, nationalities):
    st.header("Country DNA")
    st.caption("A four-surface profile for each country in the January 6 cohort.")
    country = st.selectbox("Country", sorted(players["country"].unique()), key="dna_country")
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
        st.subheader("Surface fingerprint")
        fingerprint_chart(data)
        supported = data.loc[data["sample"].eq("Meets minimum")]
        specialization = specialization_range(data)
        if specialization is None:
            st.info("At least two surfaces must meet both minimums to describe strongest, weakest, and specialization.")
        else:
            best = supported.loc[supported["win_rate"].eq(supported["win_rate"].max())]
            worst = supported.loc[supported["win_rate"].eq(supported["win_rate"].min())]
            if best.index.equals(worst.index):
                st.write(f"The {len(supported)} eligible surfaces share a {rate_text(best['win_rate'].iloc[0])} win rate.")
            else:
                best_surfaces, worst_surfaces = ", ".join(best["surface"]), ", ".join(worst["surface"])
                st.write(
                    f"**Strongest observed:** {best_surfaces} ({rate_text(best['win_rate'].iloc[0])}). "
                    f"**Weakest observed:** {worst_surfaces} ({rate_text(worst['win_rate'].iloc[0])})."
                )
            st.metric("Specialization spread", f"{specialization:.1f} pp")
        st.caption(
            "Specialization is the highest minus lowest cohort-relative surface advantage among eligible surfaces. "
            "Each surface uses its own cohort benchmark. Country codes reflect sporting nationality in the source."
        )
        with st.expander("Inspect all four surfaces"):
            show_atlas_table(data)

    st.subheader("Highest-ranked cohort players")
    st.caption("Ordered by January 6 ATP rank. Outcomes combine all four surfaces.")
    top = outcome_summary(country_rows, ["rank", "player"]).sort_values("rank").head(8)
    flat_table(top, {
        "rank": "Jan 6 rank", "player": "Player", "wins": "Wins",
        "losses": "Losses", "played": "Outcomes", "win_rate": "Win %",
    }, rates=["win_rate"])


def fingerprint_chart(frame):
    data = frame.assign(
        win_label=frame["win_rate"].map(rate_text),
        cohort_label=frame["cohort_rate"].map(rate_text),
        gap_label=frame["advantage_pp"].map(gap_text),
    )
    y = alt.Y("surface:N", title=None, sort=list(SURFACES))
    x = alt.X(
        "win_rate:Q", title="Win percentage", scale=alt.Scale(domain=[0, 1]),
        axis=alt.Axis(format="%", tickCount=6),
    )
    base = alt.Chart(data).encode(y=y)
    colors = alt.Scale(domain=list(SURFACE_COLORS), range=list(SURFACE_COLORS.values()))
    bars = base.mark_bar(size=17, cornerRadiusEnd=4).encode(
        x=x,
        color=alt.Color("surface:N", scale=colors, legend=None),
        opacity=alt.condition("datum.sample === 'Meets minimum'", alt.value(0.85), alt.value(0.32)),
        tooltip=[
            alt.Tooltip("surface:N", title="Surface"), alt.Tooltip("win_label:N", title="Country win %"),
            alt.Tooltip("cohort_label:N", title="Cohort win %"), alt.Tooltip("gap_label:N", title="Advantage"),
            alt.Tooltip("active_players:Q", title="Active players"), alt.Tooltip("played:Q", title="Outcomes"),
            alt.Tooltip("sample:N", title="Sample"),
        ],
    )
    zero_rates = bars.transform_filter("datum.played > 0 && datum.win_rate === 0").mark_circle(size=55)
    benchmark = base.mark_tick(color="#14283d", thickness=2, size=25).encode(x="cohort_rate:Q")
    labels = base.transform_filter("datum.played === 0").mark_text(
        align="left", dx=7, color="#495a6d",
    ).encode(x=alt.datum(0), text=alt.value("N/A"))
    chart = (bars + zero_rates + benchmark + labels).properties(height=170)
    st.altair_chart(chart, width="stretch")
    st.caption("Navy ticks mark the cohort win rate. Pale bars show low-sample country results.")


def player_lab(players):
    st.header("Player Lab")
    st.caption("Explore one player or compare up to four against same-surface, same-rank benchmarks.")
    with st.expander("Filter player pool and surfaces"):
        cols = st.columns(2)
        countries = cols[0].multiselect("Countries", sorted(players["country"].unique()), key="player_countries")
        surfaces = cols[1].multiselect("Surfaces", SURFACES, default=SURFACES, key="player_surfaces")
        ranks = st.slider("January 6 ranking range", *ALL_RANKS, ALL_RANKS, key="player_ranks")
        minimum = st.number_input("Minimum player outcomes per surface", min_value=1, value=MIN_OUTCOMES)
    scope = filter_players(players, [], [], SURFACES, ranks)
    candidates = scope.loc[scope["country"].isin(countries)] if countries else scope
    roster = candidates[["player_id", "player", "rank"]].drop_duplicates().sort_values("rank")
    labels = {row.player_id: f"{row.player} · #{row.rank}" for row in roster.itertuples(index=False)}
    if not labels or not surfaces:
        st.info("No players or surfaces match these filters.")
        return

    ids = st.multiselect(
        "Players", list(labels), default=list(labels)[:1], format_func=labels.__getitem__,
        max_selections=4, key="player_selection",
    )
    if not ids:
        st.info("Choose at least one player to see a profile.")
        return

    results = player_surface_results(scope, ids, tuple(surfaces))
    summary = summarize(results, ["rank", "player", "country"])
    flat_table(summary.sort_values("rank"), {
        "rank": "Jan 6 rank", "player": "Player", "country": "Country", "wins": "Wins",
        "losses": "Losses", "played": "Outcomes", "win_rate": "Win %",
    }, rates=["win_rate"])

    results["label"] = results["player_id"].map(labels)
    results["sample"] = "Low sample"
    results.loc[results["played"].ge(minimum), "sample"] = "Meets minimum"
    results.loc[results["played"].eq(0), "sample"] = "No outcomes"
    st.subheader("Performance by surface")
    player_chart(results, surfaces, single=len(ids) == 1)
    st.caption(
        "The country and cohort benchmarks include the selected player within the current rank range. "
        "Hollow points mark player estimates below the outcome minimum."
    )
    with st.expander("Inspect player and benchmark outcomes", expanded=True):
        flat_table(results, {
            "player": "Player", "surface": "Surface", "wins": "Wins", "losses": "Losses", "played": "Outcomes",
            "win_rate": "Player win %", "country_rate": "Country win %", "country_outcomes": "Country outcomes",
            "cohort_rate": "Cohort win %", "cohort_outcomes": "Cohort outcomes", "sample": "Sample",
        }, rates=["win_rate", "country_rate", "cohort_rate"])


def player_chart(frame, surfaces, *, single):
    series = frame[["surface", "win_rate", "played", "label", "sample"]]
    if single:
        country = frame[["surface", "country_rate", "country_outcomes"]].rename(
            columns={"country_rate": "win_rate", "country_outcomes": "played"}
        ).assign(label="Country benchmark", sample="Benchmark")
        cohort = frame[["surface", "cohort_rate", "cohort_outcomes"]].rename(
            columns={"cohort_rate": "win_rate", "cohort_outcomes": "played"}
        ).assign(label="Cohort benchmark", sample="Benchmark")
        series = pd.concat([series, country, cohort], ignore_index=True)
    data = series.loc[series["win_rate"].notna()].copy()
    if data.empty:
        st.info("No played outcomes on the selected surfaces.")
        return
    chart = alt.Chart(data).mark_point(size=115, strokeWidth=2, filled=True).encode(
        x=alt.X("surface:N", title=None, sort=surfaces, axis=alt.Axis(labelAngle=0, labelExpr="split(datum.label, ' ')")),
        xOffset=alt.XOffset("label:N"),
        y=alt.Y("win_rate:Q", title="Win percentage", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%")),
        color=alt.Color("label:N", title=None, legend=alt.Legend(orient="bottom", columns=2),
                        scale=alt.Scale(range=["#17695e", "#9d4938", "#3475a7", "#78648f"])),
        fillOpacity=alt.condition("datum.sample === 'Low sample'", alt.value(0), alt.value(0.86)),
        tooltip=[
            alt.Tooltip("label:N", title="Series"), alt.Tooltip("surface:N", title="Surface"),
            alt.Tooltip("win_rate:Q", title="Win %", format=".1%"), alt.Tooltip("played:Q", title="Outcomes"),
            alt.Tooltip("sample:N", title="Sample"),
        ],
    ).properties(height=265)
    st.altair_chart(chart, width="stretch")


def matchup_lab(players):
    st.header("Surface Matchup Lab")
    st.caption("Compare the two groups’ recorded results against all observed opponents on one surface.")
    countries = sorted(players["country"].unique())
    if len(countries) < 2:
        st.info("A comparison needs at least two countries in the cohort data.")
        return
    with st.container(border=True):
        cols = st.columns(3)
        a = cols[0].selectbox("Country A", countries, key="matchup_a")
        b = cols[1].selectbox("Country B", [country for country in countries if country != a], key="matchup_b")
        surface = cols[2].selectbox("Surface", SURFACES, key="matchup_surface")
        ranks = st.slider("January 6 ranking range", *ALL_RANKS, ALL_RANKS, key="matchup_ranks")
        min_players, min_outcomes = sample_inputs("matchup")

    scope = filter_players(players, [], [], SURFACES, ranks)
    results, difference = country_comparison(
        scope, a, b, surface, min_players=min_players, min_outcomes=min_outcomes,
    )
    if difference is None:
        st.info("Both groups must meet the minimum sample requirements to report an observed gap.")
    else:
        with st.container(border=True):
            st.metric(f"Observed win-rate difference · {a} minus {b}", gap_text(difference))
            matchup_chart(results, surface)
    show_atlas_table(results)
    st.caption(
        "The table compares each group with the same-surface cohort in the selected rank range. "
        "The gap describes historical results across opponents. A future matchup calls for separate predictive evidence."
    )


def matchup_chart(frame, surface):
    points = alt.Chart(frame).mark_circle(size=165, color=SURFACE_COLORS[surface]).encode(
        x=alt.X("win_rate:Q", title="Win percentage", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%")),
        y=alt.Y("country:N", sort=frame["country"].tolist(), title=None),
        tooltip=[
            alt.Tooltip("country:N", title="Country"),
            alt.Tooltip("win_rate:Q", title="Win percentage", format=".1%"),
            alt.Tooltip("active_players:Q", title="Active players"),
            alt.Tooltip("played:Q", title="Outcomes"),
        ],
    )
    benchmark = alt.Chart(frame.head(1)).mark_rule(
        color="#61788d", strokeDash=[4, 4],
    ).encode(x="cohort_rate:Q")
    st.altair_chart((benchmark + points).properties(height=110), width="stretch")
    st.caption(f"Dashed line: {rate_text(frame['cohort_rate'].iloc[0])} for the selected-rank cohort on {surface}.")


def research_lab(players):
    st.header("Research Lab")
    st.caption("See how a country’s surface advantage changes across January 6 ranking bands.")
    selectors = st.columns(2)
    country = selectors[0].selectbox("Country", sorted(players["country"].unique()), key="research_country")
    surface = selectors[1].selectbox("Surface", SURFACES, key="research_surface")
    with st.expander("Sample requirements"):
        min_players, min_outcomes = sample_inputs("research")
    frame = rank_band_evidence(players, country, surface, min_players=min_players, min_outcomes=min_outcomes)
    supported = frame.loc[frame["sample"].eq("Meets minimum")]
    describe_rank_bands(supported)
    if not supported.empty:
        rank_chart(supported)
    flat_table(frame, {
        "band": "January 6 rank band", "active_players": "Country players", "played": "Country outcomes",
        "cohort_outcomes": "Cohort outcomes", "win_rate": "Country win %", "cohort_rate": "Cohort win %",
        "advantage_pp": "Advantage", "sensitivity_low": "Sensitivity low",
        "sensitivity_high": "Sensitivity high", "sample": "Sample",
    }, rates=["win_rate", "cohort_rate"], gaps=["advantage_pp", "sensitivity_low", "sensitivity_high"])
    st.caption(
        "Each benchmark uses all cohort outcomes on this surface within the same band. "
        "Rank stratification is descriptive. Tournament selection, opponents, and player mix still differ."
    )
    st.caption(
        "Sensitivity ranges recompute the gap after dropping each focal-country player’s outcomes from both rates, one player at a time. "
        "The range requires at least three active country players and enough outcomes after every removal. "
        "These ranges measure dependence on individual players. Repeated outcomes and two sides of a single match can be related."
    )
    with st.expander("Inspect players behind a rank band"):
        band = st.selectbox("Rank band", list(RANK_BANDS), key="research_band")
        full_band = st.checkbox("Include every country in the benchmark")
        sample = filter_players(players, [], [] if full_band else [country], [surface], RANK_BANDS[band])
        if sample.empty:
            st.info("No player records match this surface and rank band.")
        else:
            flat_table(sample.sort_values("rank"), {
                "rank": "Jan 6 rank", "player": "Player", "country": "Country", "wins": "Wins",
                "losses": "Losses", "played": "Outcomes", "win_rate": "Win %",
            }, rates=["win_rate"])


def describe_rank_bands(supported):
    if len(supported) < 2:
        st.info("At least two rank bands must meet both minimums to assess whether the direction persists.")
        return
    gaps = supported["advantage_pp"]
    if gaps.gt(1e-9).all() or gaps.lt(-1e-9).all():
        direction = "above" if gaps.gt(0).all() else "below"
        st.write(f"The country’s observed win rate is {direction} the cohort benchmark in all {len(gaps)} eligible rank bands.")
    else:
        st.write(f"The direction varies or includes parity across the {len(gaps)} eligible rank bands.")


def rank_chart(frame):
    data = frame.assign(
        gap_label=frame["advantage_pp"].map(gap_text),
        low_label=frame["sensitivity_low"].map(gap_text),
        high_label=frame["sensitivity_high"].map(gap_text),
    )
    base = alt.Chart(data).encode(
        y=alt.Y("band:N", title=None, sort=list(RANK_BANDS)),
    )
    x_axis = alt.Axis(title="Country advantage (percentage points)")
    points = base.mark_circle(color="#17695e", size=105).encode(
        x=alt.X("advantage_pp:Q", axis=x_axis),
        tooltip=[
            alt.Tooltip("band:N", title="Rank band"), alt.Tooltip("gap_label:N", title="Advantage"),
            alt.Tooltip("played:Q", title="Country outcomes"), alt.Tooltip("cohort_outcomes:Q", title="Cohort outcomes"),
            alt.Tooltip("low_label:N", title="Sensitivity low"), alt.Tooltip("high_label:N", title="Sensitivity high"),
        ],
    )
    intervals = base.mark_rule(color="#59788c", strokeWidth=5, opacity=0.62).encode(
        x="sensitivity_low:Q", x2="sensitivity_high:Q",
    )
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(color="#61788d", strokeDash=[4, 4]).encode(x="zero:Q")
    st.altair_chart((zero + intervals + points).properties(height=150), width="stretch")
    st.caption("Dots show within-band advantage. Lines, where available, show the leave-one-player-out sensitivity range.")
