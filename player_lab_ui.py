"""Player profiles and weighted surface benchmarks for Player Lab."""

from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from analytics import SURFACES, filter_players, player_surface_results, summarize
from country_names import country_label, country_name
from design import ASSETS, page_intro
from research_ui import ALL_RANKS, MIN_OUTCOMES, SURFACE_COLORS, flat_table, rate_text

PLAYER_COLORS = ("#102238", "#C77658", "#238874", "#8978B7")
BENCHMARK_COLORS = {"country": "#4587C8", "cohort": "#68798A"}


def player_lab(players):
    st.html(ASSETS / "player-lab.css")
    page_intro("Player Lab", "Follow one player’s record or compare up to four across the same surfaces.")
    picker, filters = st.columns([5, 2], vertical_alignment="bottom")
    with filters.popover("Filters", icon=":material/tune:", width="stretch"):
        countries = st.multiselect(
            "Countries", sorted(players["country"].unique(), key=country_name),
            format_func=country_label, key="player_countries",
        )
        surfaces = st.multiselect("Surfaces", SURFACES, default=SURFACES, key="player_surfaces")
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

    ids = picker.multiselect(
        "Players", list(labels), default=list(labels)[:1], format_func=labels.__getitem__,
        max_selections=4, placeholder="Select up to four players", key="player_selection",
    )
    if not ids:
        st.info("Choose at least one player to see a profile.")
        return

    inclusive = player_surface_results(scope, ids, tuple(surfaces))
    excluded = player_surface_results(scope, ids, tuple(surfaces), leave_one_out=True)
    profile = summarize(inclusive, ["player_id", "player", "rank", "country"]).sort_values("rank")
    colors = dict(zip(profile["player_id"], PLAYER_COLORS))
    profile_cards(profile, colors)

    with st.container(key="player-court"):
        st.subheader("Performance by surface")
        if len(ids) == 1:
            focal = ids[0]
            settings = st
        else:
            chart_view, settings = st.columns([3, 2], vertical_alignment="bottom")
            options = {0: "Compare selected players"}
            options.update({player: f"{labels[player]} and benchmarks" for player in profile["player_id"]})
            choice = chart_view.selectbox(
                "Chart view", options, format_func=options.__getitem__, key="player_chart_focus",
            )
            focal = choice or None

        leave_one_out = settings.toggle("Leave This Player Out", key="player_leave_one_out", help=(
            "Remove each focal player’s wins and losses from their own country benchmark. "
            "Both benchmarks use the January 6 ranking range."
        ))
        results = (excluded if leave_one_out else inclusive).assign(
            sample=lambda rows: sample_status(rows["played"], minimum),
            country_sample=lambda rows: sample_status(rows["country_outcomes"], minimum),
            cohort_sample=lambda rows: sample_status(rows["cohort_outcomes"], minimum),
        )
        plot = results if focal is None else results.loc[results["player_id"].eq(focal)]
        player_chart(
            plot, surfaces, minimum, colors, labels,
            show_benchmarks=focal is not None, leave_one_out=leave_one_out,
        )
        st.caption(f"Sample counts accompany each marker. Hollow markers have fewer than {minimum:,} outcomes.")

    reference_id = focal or profile["player_id"].iloc[0]
    reference = profile.loc[profile["player_id"].eq(reference_id)].iloc[0]
    with st.container(key="player-reference"):
        st.subheader("Inside the country benchmark")
        st.caption(
            f"{reference['player']} · {country_label(reference['country'])} · "
            "Selected surfaces and ranking range"
        )
        reference_cards(
            inclusive.loc[inclusive["player_id"].eq(reference_id)],
            excluded.loc[excluded["player_id"].eq(reference_id)],
            leave_one_out,
        )
        st.caption(
            "The peer benchmark removes the player’s own outcomes. "
            "The cohort benchmark always pools all players in the selected rank range."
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


def profile_cards(profile, colors):
    single = len(profile) == 1
    cards = []
    for row in profile.itertuples(index=False):
        featured = " pl-profile--feature" if single else ""
        metrics = (
            ("Win rate", rate_text(row.win_rate)), ("Wins", f"{row.wins:,}"),
            ("Losses", f"{row.losses:,}"), ("Outcomes", f"{row.played:,}"),
        )
        score = "".join(f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in metrics)
        cards.append(f"""
            <article class="pl-profile{featured}" style="--pl-player-color:{colors[row.player_id]}">
                <div class="pl-identity">
                    <div>
                        <h2 class="pl-name">{escape(row.player)}</h2>
                        <p class="pl-country">{escape(country_label(row.country))}</p>
                    </div>
                    <div class="pl-rank" aria-label="January 6 ATP rank {row.rank}">
                        <strong>#{row.rank}</strong>
                        <small>Jan 6 ATP rank</small>
                    </div>
                </div>
                <dl class="pl-score">{score}</dl>
            </article>
        """)
    mode = "profile" if single else "comparison"
    st.html(f'<div class="pl-profiles" data-mode="{mode}">{"".join(cards)}</div>')


def reference_cards(inclusive, excluded, leave_one_out):
    cards = []
    rates = []
    modes = (("Inclusive country", inclusive, not leave_one_out), ("Peers only", excluded, leave_one_out))
    for mode, data, active in modes:
        outcomes = int(data["country_outcomes"].sum())
        weighted_rate = (data["country_rate"] * data["country_outcomes"]).sum() / outcomes if outcomes else float("nan")
        rates.append(weighted_rate)
        width = weighted_rate * 100 if outcomes else 0
        label = " · In use" if active else ""
        cards.append(f"""
            <article data-active="{str(active).lower()}">
                <small>{mode}{label}</small>
                <strong>{rate_text(weighted_rate)}</strong>
                <div class="pl-reference-track" aria-hidden="true"><span style="width:{width:.2f}%"></span></div>
                <small>{outcomes:,} outcomes</small>
            </article>
        """)
    st.html('<div class="pl-reference-grid">' + "".join(cards) + "</div>")
    difference = 100 * (rates[1] - rates[0])
    if pd.notna(difference) and abs(difference) >= 0.05:
        direction = "above" if difference > 0 else "below"
        st.caption(f"The peer rate is {abs(difference):.1f} percentage points {direction} the inclusive rate across these surfaces.")


def player_chart(frame, surfaces, minimum, colors, labels, *, show_benchmarks, leave_one_out):
    series = frame[["surface", "win_rate", "played", "sample"]].assign(
        label=frame["rank"].map(lambda rank: f"Rank #{rank}"),
        detail=frame["player_id"].map(labels), source="Player",
    )
    identities = frame[["player_id", "rank"]].drop_duplicates()
    palette = {
        f"Rank #{row.rank}": (colors[row.player_id], labels[row.player_id], "player")
        for row in identities.itertuples(index=False)
    }
    if show_benchmarks:
        for benchmark, color in BENCHMARK_COLORS.items():
            label = benchmark.capitalize()
            sample = frame[["surface", f"{benchmark}_rate", f"{benchmark}_outcomes", f"{benchmark}_sample"]].rename(
                columns={
                    f"{benchmark}_rate": "win_rate", f"{benchmark}_outcomes": "played",
                    f"{benchmark}_sample": "sample",
                }
            )
            detail = "Country peers" if benchmark == "country" and leave_one_out else f"{label} benchmark"
            series = pd.concat([
                series, sample.assign(label=label, detail=detail, source=label),
            ], ignore_index=True)
            palette[label] = (color, detail, benchmark)

    data = series.loc[series["win_rate"].notna()].copy()
    if data.empty:
        st.info("No competitive outcomes on these surfaces.")
        return

    legend = []
    for label, (color, name, source) in palette.items():
        legend.append(
            f'<span class="pl-legend-item"><i class="pl-legend-marker pl-legend-marker--{source}" '
            f'aria-hidden="true" style="--pl-marker-color:{color}"></i>'
            f'<span class="pl-legend-full">{escape(name)}</span><span class="pl-legend-compact">{label}</span></span>'
        )
    if data["played"].lt(minimum).any():
        legend.append(
            '<span class="pl-legend-item"><i class="pl-legend-marker pl-legend-marker--sparse" '
            'aria-hidden="true"></i>Low sample</span>'
        )
    st.html('<div class="pl-legend" aria-label="Chart legend">' + "".join(legend) + "</div>")

    data["ink"] = data["label"].map(lambda label: palette[label][0])
    data["outcome_label"] = data["played"].map(lambda count: f"n={count:,}")
    data["start"] = 0
    order = list(palette)
    surface_axis = alt.Y(
        "surface:N", title=None, sort=list(surfaces), scale=alt.Scale(domain=list(surfaces)),
        axis=alt.Axis(labelLimit=100, labelPadding=8, labelFontSize=12),
    )
    rate_axis = alt.X(
        "win_rate:Q", title="Observed win percentage",
        scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%", tickCount=5),
    )
    tint = pd.DataFrame({
        "surface": surfaces, "paint": [SURFACE_COLORS[surface] for surface in surfaces],
        "start": 0, "end": 1,
    })
    range_start = alt.X(
        "start:Q", title="Observed win percentage",
        scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%", tickCount=5),
    )
    courts = alt.Chart(tint).mark_rect(opacity=.10, cornerRadius=4).encode(
        x=range_start, x2="end:Q", y=surface_axis,
        color=alt.Color("paint:N", scale=None, legend=None),
    )
    base = alt.Chart(data).encode(
        x=rate_axis, y=surface_axis, yOffset=alt.YOffset("label:N", sort=order),
    )
    color = alt.Color("ink:N", scale=None, legend=None)
    records = base.transform_filter("datum.source === 'Player'").mark_rule(
        strokeWidth=2.2, opacity=.48,
    ).encode(x=range_start, x2="win_rate:Q", color=color)
    points = base.mark_point(size=100, strokeWidth=2.15, filled=True).encode(
        color=color, stroke=alt.Stroke("ink:N", scale=None, legend=None),
        shape=alt.Shape(
            "source:N", scale=alt.Scale(
                domain=["Player", "Country", "Cohort"], range=["circle", "square", "diamond"],
            ), legend=None,
        ),
        fillOpacity=alt.condition(f"datum.played < {minimum}", alt.value(0), alt.value(1)),
        tooltip=[
            alt.Tooltip("detail:N", title="Series"), alt.Tooltip("surface:N", title="Surface"),
            alt.Tooltip("win_rate:Q", title="Win rate", format=".1%"), alt.Tooltip("played:Q", title="Outcomes"),
            alt.Tooltip("sample:N", title="Sample"),
        ],
    )
    outcome_labels = base.mark_text(align="left", dx=9, fontSize=11, color="#536677").encode(text="outcome_label:N")
    chart = (courts + records + points + outcome_labels).properties(
        padding={"top": 7, "left": 4, "bottom": 6, "right": 50},
    ).configure_view(stroke=None).configure_axis(
        domain=False, tickColor="#dfe5e2", gridColor="#e6ebe8", labelColor="#475d70", titleColor="#475d70",
    )
    chart_height = max(175, len(surfaces) * (31 + 13 * len(order)) + 28)
    st.altair_chart(chart, width="stretch", height=chart_height)


def player_insights(frame, minimum):
    with st.container(key="player-insight"):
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
                st.markdown(f"**{name}**  \n" + "  \n".join(findings))
            else:
                st.caption(f"{name} has no surface comparison with at least {minimum:,} outcomes on each side.")
        st.caption("Each summary shows the largest absolute gap that meets the sample minimum.")
