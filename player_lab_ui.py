"""Individual outcomes and weighted comparison benchmarks for Player Lab."""

from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from analytics import SURFACES, filter_players, player_surface_results, summarize
from country_names import country_label, country_name
from research_ui import ALL_RANKS, MIN_OUTCOMES, flat_table, rate_text

PLAYER_COLORS = ("#14283d", "#a4503f", "#29785c", "#685381")
BENCHMARK_COLORS = ("#25806e", "#64748b")
CARD_STYLE = """
<style>
.player-lineup {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 13rem), 1fr));
    gap: .7rem;
}
.player-result {
    min-width: 0;
    padding: .92rem 1rem;
    background: #fffefa;
    border: 1px solid #dce0df;
    border-top: 3px solid var(--player-color);
    border-radius: .62rem;
}
.player-result .player-rank {
    margin: 0 0 .26rem;
    font-size: .75rem;
    font-weight: 650;
    color: #4e6072;
}
.player-result h3 {
    margin: 0;
    padding: 0;
    font-size: 1.18rem;
    line-height: 1.2;
    overflow-wrap: anywhere;
}
.player-result .player-country { margin: .24rem 0 .65rem; font-size: .81rem; color: #4e6072; }
.player-result .player-rate {
    display: block;
    margin-bottom: .12rem;
    font-size: 1.45rem;
    line-height: 1.1;
    color: #14283d;
    font-variant-numeric: tabular-nums;
}
.player-result .player-rate span { margin-left: .22rem; font-size: .73rem; font-weight: 500; color: #4e6072; }
.player-result .player-record { margin: 0; font-size: .76rem; color: #4e6072; }
@media (min-width: 350px) and (max-width: 660px) {
    .player-lineup:has(.player-result:nth-child(2)) { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .player-result { padding: .72rem; }
}
</style>
"""


def player_lab(players):
    st.header("Player Lab")
    st.caption("Compare up to four players within the same surfaces and January 6 ranking range.")
    with st.expander("Filter player pool and surfaces"):
        controls = st.columns(2)
        country_options = sorted(players["country"].unique(), key=country_name)
        countries = controls[0].multiselect(
            "Countries", country_options, format_func=country_label, key="player_countries",
        )
        surfaces = controls[1].multiselect("Surfaces", SURFACES, default=SURFACES, key="player_surfaces")
        ranks = st.slider("January 6 ranking range", *ALL_RANKS, ALL_RANKS, key="player_ranks")
        minimum = st.number_input(
            "Minimum outcomes per surface", min_value=1, value=MIN_OUTCOMES, key="player_minimum",
        )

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

    leave_one_out = st.toggle("Leave This Player Out", key="player_leave_one_out", help=(
        "Exclude each focal player’s own wins and losses from their country benchmark. "
        "The cohort benchmark still includes all players in the ranking range."
    ))
    results = player_surface_results(scope, ids, tuple(surfaces), leave_one_out=leave_one_out)
    results["sample"] = sample_status(results["played"], minimum)
    results["country_sample"] = sample_status(results["country_outcomes"], minimum)
    results["cohort_sample"] = sample_status(results["cohort_outcomes"], minimum)
    profile = summarize(results, ["player_id", "player", "rank", "country"]).sort_values("rank")
    colors = dict(zip(profile["player_id"], PLAYER_COLORS))
    overview_cards(profile, colors)

    with st.container(border=True):
        st.subheader("Performance by surface")
        if len(ids) == 1:
            focal = ids[0]
        else:
            options = {0: "Compare selected players"}
            options.update({player: f"{labels[player]} and benchmarks" for player in profile["player_id"]})
            choice = st.selectbox(
                "Chart view", options, format_func=options.__getitem__,
                key="player_chart_focus",
            )
            focal = choice or None
        plot = results if focal is None else results.loc[results["player_id"].eq(focal)]
        player_chart(plot, surfaces, minimum, colors, labels, show_benchmarks=focal is not None)
        country_note = (
            "The country benchmark uses other players from the same country."
            if leave_one_out else "The inclusive country benchmark includes the focal player."
        )
        st.caption(
            f"{country_note} Both benchmarks use the selected rank range. The cohort pools every country. "
            f"Hollow markers have fewer than {minimum:,} outcomes."
        )

    st.subheader("Observed performance")
    player_insights(plot, minimum)
    with st.expander("Inspect player and benchmark outcomes"):
        details = results.assign(country_name=results["country"].map(country_label))
        flat_table(details, {
            "player": "Player", "country_name": "Country", "surface": "Surface",
            "wins": "Wins", "losses": "Losses", "played": "Outcomes", "win_rate": "Player win %",
            "sample": "Sample", "country_rate": "Country win %", "country_outcomes": "Country outcomes",
            "country_players": "Country active players", "country_sample": "Country sample",
            "cohort_rate": "Cohort win %", "cohort_outcomes": "Cohort outcomes", "cohort_sample": "Cohort sample",
        }, rates=["win_rate", "country_rate", "cohort_rate"])


def sample_status(outcomes, minimum):
    return outcomes.map(
        lambda count: "No outcomes" if not count else "Low sample" if count < minimum else "Meets minimum"
    )


def overview_cards(profile, colors):
    cards = []
    for row in profile.itertuples(index=False):
        cards.append(f"""
            <article class="player-result" style="--player-color:{colors[row.player_id]}">
                <p class="player-rank">January 6 rank #{row.rank}</p>
                <h3>{escape(row.player)}</h3>
                <p class="player-country">{escape(country_label(row.country))}</p>
                <strong class="player-rate">{rate_text(row.win_rate)}<span>win rate</span></strong>
                <p class="player-record">{row.wins:,} wins · {row.losses:,} losses<br>{row.played:,} outcomes</p>
            </article>
        """)
    st.html(CARD_STYLE + '<div class="player-lineup">' + "".join(cards) + "</div>")


def player_chart(frame, surfaces, minimum, colors, labels, *, show_benchmarks):
    series = frame[["surface", "win_rate", "played", "sample"]].assign(
        label=frame["rank"].map(lambda rank: f"Rank #{rank}"),
        detail=frame["player_id"].map(labels), source="Player",
    )
    palette = {
        f"Rank #{row.rank}": colors[row.player_id]
        for row in frame[["player_id", "rank"]].drop_duplicates().itertuples(index=False)
    }
    if show_benchmarks:
        for benchmark, color in zip(("country", "cohort"), BENCHMARK_COLORS):
            label = benchmark.capitalize()
            sample = frame[["surface", f"{benchmark}_rate", f"{benchmark}_outcomes", f"{benchmark}_sample"]].rename(
                columns={
                    f"{benchmark}_rate": "win_rate", f"{benchmark}_outcomes": "played",
                    f"{benchmark}_sample": "sample",
                }
            )
            series = pd.concat([
                series, sample.assign(label=label, detail=f"{label} benchmark", source=label),
            ], ignore_index=True)
            palette[label] = color

    data = series.loc[series["win_rate"].notna()].copy()
    if data.empty:
        st.info("No competitive outcomes on these surfaces.")
        return
    data["outcome_label"] = data["played"].map(lambda count: f"n={count:,}")
    order = list(palette)
    colors_by_label = alt.Scale(domain=order, range=list(palette.values()))
    base = alt.Chart(data).encode(
        x=alt.X("win_rate:Q", title="Observed win percentage", scale=alt.Scale(domain=[0, 1]),
                axis=alt.Axis(format="%", tickCount=5)),
        y=alt.Y("surface:N", title=None, sort=list(surfaces), scale=alt.Scale(domain=list(surfaces)),
                axis=alt.Axis(labelLimit=110, labelPadding=8)),
        yOffset=alt.YOffset("label:N", sort=order),
    )
    points = base.mark_point(size=98, strokeWidth=2, filled=True).encode(
        color=alt.Color(
            "label:N", title=None, scale=colors_by_label,
            legend=alt.Legend(orient="bottom", columns=2, labelLimit=120, symbolType="square"),
        ),
        stroke=alt.Stroke("label:N", scale=colors_by_label, legend=None),
        shape=alt.Shape("source:N", scale=alt.Scale(
            domain=["Player", "Country", "Cohort"], range=["circle", "square", "diamond"],
        ), legend=None),
        fillOpacity=alt.condition(f"datum.played < {minimum}", alt.value(0), alt.value(0.90)),
        tooltip=[
            alt.Tooltip("detail:N", title="Series"), alt.Tooltip("surface:N", title="Surface"),
            alt.Tooltip("win_rate:Q", title="Win %", format=".1%"), alt.Tooltip("played:Q", title="Player outcomes"),
            alt.Tooltip("sample:N", title="Sample"),
        ],
    )
    label = base.encode(text="outcome_label:N")
    partition = "datum.win_rate >= 0.68"
    left = label.transform_filter(partition).mark_text(align="right", dx=-9, fontSize=10, color="#4e6072")
    right = label.transform_filter(f"!({partition})").mark_text(align="left", dx=9, fontSize=10, color="#4e6072")
    chart_height = max(175, len(surfaces) * (32 + 13 * len(order)) + 55)
    st.altair_chart(points + left + right, width="stretch", height=chart_height)


def player_insights(frame, minimum):
    for _, data in frame.groupby("player_id", sort=False):
        player = data.iloc[0]
        name = f"{player['player']} (#{player['rank']})"
        findings = []
        for ref in ("country", "cohort"):
            comparable = data.loc[data["played"].ge(minimum) & data[f"{ref}_outcomes"].ge(minimum)]
            if comparable.empty:
                continue
            gaps = (comparable["win_rate"] - comparable[f"{ref}_rate"]) * 100
            strongest = gaps.abs().idxmax()
            gap = gaps.loc[strongest]
            surface = comparable.loc[strongest, "surface"]
            n_player = int(comparable.loc[strongest, "played"])
            n_benchmark = int(comparable.loc[strongest, f"{ref}_outcomes"])
            if abs(gap) < 0.05:
                direction = f"level with the {ref} benchmark"
            else:
                direction = f"{abs(gap):.1f} pp {'above' if gap > 0 else 'below'} the {ref} benchmark"
            findings.append(f"**{surface}** · {direction} ({n_player:,} player / {n_benchmark:,} benchmark outcomes)")
        if findings:
            st.markdown(f"**{name}** · " + "  \n".join(findings))
        else:
            st.caption(f"{name} has no like-for-like surface comparison with {minimum:,} or more outcomes on each side.")
    st.caption("The summaries show the largest absolute gap that meets the sample minimum for each benchmark.")
