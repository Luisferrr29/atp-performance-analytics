"""Editorial overview of the fixed-cohort study and its live observations."""

from base64 import b64encode
from html import escape
from pathlib import Path

import streamlit as st

from analytics import SURFACES, country_surface_results, mark_samples, summarize, surface_findings
from country_names import country_name
from research_ui import (
    DISCOVER_MIN_OUTCOMES,
    DISCOVER_MIN_PLAYERS,
    SURFACE_COLORS,
    findings_conclusion,
    gap_text,
    rate_text,
    surface_key,
    surface_matrix,
)
from star_impact import star_player_impact

STYLES = Path(__file__).resolve().parent / "assets" / "discover.css"
COURT = STYLES.with_name("discover-court.svg")
# The aggregate views do not expose tournament IDs. See the study population in README.md.
STUDY_TOURNAMENTS = 12


def research_hero():
    st.html(STYLES)
    court_image = b64encode(COURT.read_bytes()).decode("ascii")
    st.html(f"""
        <section class="discover-hero" aria-labelledby="discover-title">
          <div class="discover-hero-copy">
            <p class="discover-season">2025 season study</p>
            <h1 id="discover-title">Beyond the Surface.</h1>
            <p class="discover-question">Does nationality relate to how tennis players perform across different courts?</p>
            <p class="discover-message">Discover the patterns behind the world's top tennis players.</p>
          </div>
          <div class="discover-court" aria-hidden="true"
               style="background-image: url('data:image/svg+xml;base64,{court_image}')"></div>
        </section>
    """)


def _cohort_metrics(players):
    played = int(players["played"].sum())
    rate = rate_text(players["wins"].sum() / played) if played else "N/A"
    metrics = (
        ("ATP Top 100 cohort", players["player_id"].nunique(), "January 6, 2025 snapshot"),
        ("Countries represented", players["country"].nunique(), "Across players in the view"),
        ("Tournament sample", STUDY_TOURNAMENTS, "ATP events in the source study"),
        ("Observed player outcomes", played, f"{rate} cohort win rate" if played else "No competitive outcomes"),
    )
    with st.container(key="discover-metrics"):
        for column, (label, value, caption) in zip(st.columns(4), metrics, strict=True):
            column.metric(label, f"{value:,}")
            column.caption(caption)


def notable_findings(frame):
    """Show both directions when available, filling remaining slots with the largest gaps."""
    visible = frame.loc[frame["sample"].eq("Meets minimum") & frame["advantage_pp"].abs().ge(0.05)]
    leaders = surface_findings(visible)
    remaining = visible.drop(index=[row.name for row in leaders])
    remaining = remaining.assign(magnitude=remaining["advantage_pp"].abs()).sort_values(
        ["magnitude", "played", "country", "surface"], ascending=[False, False, True, True],
    )
    return leaders + [row for _, row in remaining.head(4 - len(leaders)).iterrows()]


def _finding_cards(findings):
    if not findings:
        st.info("No finding qualifies for a highlight at these sample minimums.")
        return

    cards = []
    for result in findings:
        name = escape(country_name(result["country"]))
        surface = result["surface"]
        direction = "above" if result["advantage_pp"] > 0 else "below"
        active = int(result["active_players"])
        played = int(result["played"])
        below_default = active < DISCOVER_MIN_PLAYERS or played < DISCOVER_MIN_OUTCOMES
        qualification = '<strong>Below Discover’s default minimums</strong><br>' if below_default else ""
        cards.append(f"""
            <article class="discover-finding" style="--finding-surface: {SURFACE_COLORS[surface]}">
              <p class="discover-finding-surface">{surface}</p>
              <h3>{name}</h3>
              <p class="discover-finding-gap">{gap_text(result['advantage_pp'])}</p>
              <p class="discover-finding-context">{direction.capitalize()} the cohort on this surface</p>
              <p class="discover-finding-explanation">
                A <strong>{rate_text(result['win_rate'])}</strong> observed win rate versus the cohort’s
                <strong>{rate_text(result['cohort_rate'])}</strong> across {result['cohort_outcomes']:,} outcomes.
              </p>
              <p class="discover-finding-sample">{qualification}{active:,} active {'player' if active == 1 else 'players'} ·
                {played:,} {'outcome' if played == 1 else 'outcomes'}</p>
            </article>
        """)
    st.html(f'<div class="discover-findings">{"".join(cards)}</div>')


def _research_answer(data):
    st.header("What Does the Evidence Actually Suggest?")
    conclusion = escape(findings_conclusion(data))
    st.html(f"""
        <div class="discover-evidence">
          <article class="discover-evidence-supported">
            <h3>What the sample supports</h3>
            <p>{conclusion}</p>
          </article>
          <article class="discover-evidence-uncertain">
            <h3>What remains uncertain</h3>
            <p>Rank, tournament selection and the mix of players can shape these gaps. The study describes
               associations. Establishing a causal effect of nationality would require a different study design.</p>
          </article>
        </div>
    """)


@st.cache_data(show_spinner=False, max_entries=16)
def featured_star(players, *, min_players, min_outcomes):
    """Find the largest visible rate change with adequate samples on both sides."""
    roster = summarize(players, ["country", "player_id", "player", "rank"])
    roster = roster.loc[roster["played"].gt(0)]
    countries = roster.groupby("country")
    country_wins = countries["wins"].transform("sum")
    country_played = countries["played"].transform("sum")
    remaining_played = country_played - roster["played"]
    eligible = countries["played"].transform("size").gt(min_players) & remaining_played.ge(min_outcomes)
    # Rank the same weighted comparisons in one pass and use the shared impact calculation for display.
    remaining_rate = (country_wins - roster["wins"]).div(remaining_played.where(eligible))
    change = (remaining_rate - country_wins.div(country_played)).abs() * 100
    candidates = roster.assign(change=change).loc[change.ge(0.05)].sort_values(
        ["change", "wins", "rank"], ascending=[False, False, True],
    )
    if candidates.empty:
        return None

    player = candidates.iloc[0]
    country = player["country"]
    summary, _ = star_player_impact(
        players.loc[players["country"].eq(country)], country, player["player_id"],
        min_players=min_players, min_outcomes=min_outcomes,
    )
    return player.to_dict(), summary


def _open_country_dna(country=None, player_id=None):
    st.session_state["navigation"] = "Country DNA"
    if country is not None:
        st.session_state["dna_country"] = country
        st.session_state["dna_star_player"] = player_id


def _star_teaser(players, *, min_players, min_outcomes):
    featured = featured_star(players, min_players=min_players, min_outcomes=min_outcomes)
    with st.container(key="discover-star"):
        st.header("Can One Superstar Change a Country's Story?")
        if featured is None:
            st.markdown(
                "A country’s pooled win rate can depend on who played. At the current sample minimums, "
                "the data offer no qualifying player removal with a change large enough to display."
            )
            st.button("Explore Country DNA", type="primary", key="discover_country_dna", on_click=_open_country_dna)
            return

        player, summary = featured
        name = escape(player["player"])
        country = escape(country_name(player["country"]))
        rows = []
        for label, prefix in (("All players", "before"), (f"Without {name}", "after")):
            rate = summary[f"{prefix}_win_rate"]
            active = int(summary[f"{prefix}_active_players"])
            played = int(summary[f"{prefix}_played"])
            rows.append(f"""
                <div class="discover-star-row discover-star-{prefix}">
                  <div><span>{label}</span><strong>{rate_text(rate)}</strong></div>
                  <div class="discover-star-track" aria-hidden="true">
                    <span style="width: {rate:.4%}"></span>
                  </div>
                  <small>{active:,} active {'player' if active == 1 else 'players'} ·
                    {played:,} {'outcome' if played == 1 else 'outcomes'}</small>
                </div>
            """)
        st.html(f"""
          <div class="discover-star-layout">
            <div class="discover-star-player">
              <p class="discover-star-country">{country}</p>
              <h3>{name}</h3>
              <p>{name} contributed <strong>{summary['player_wins']:,} of {summary['before_wins']:,}</strong>
                country wins. The adjusted rate uses the remaining players’ wins and outcomes.</p>
            </div>
            <div class="discover-star-score">
              {''.join(rows)}
              <p class="discover-star-change">
                <span>Win-rate change after removal</span><strong>{gap_text(summary['change_pp'])}</strong>
              </p>
            </div>
          </div>
        """)
        st.caption("Largest observed change across qualifying player removals, pooling all four surfaces.")
        if (
            summary["after_active_players"] < DISCOVER_MIN_PLAYERS
            or summary["after_played"] < DISCOVER_MIN_OUTCOMES
        ):
            st.caption("The remaining sample is below Discover’s default minimums.")
        st.button(
            "Explore Country DNA", type="primary", key="discover_country_dna", on_click=_open_country_dna,
            args=(player["country"], player["player_id"]),
        )


def discover(players, nationalities):
    _cohort_metrics(players)
    data, mismatch = country_surface_results(players, nationalities)
    if mismatch:
        st.warning("The nationality view totals differ from the player view. Results below use verified player outcomes.")

    with st.container(key="discover-story"):
        st.header("The Story Behind the Numbers")
        st.write("The largest observed gaps between a country's win rate and the cohort on the same surface.")
        findings_slot = st.container()
        with st.expander("Finding thresholds"):
            st.caption(
                f"Discover starts at {DISCOVER_MIN_PLAYERS} active players and {DISCOVER_MIN_OUTCOMES} outcomes "
                "per country and surface to keep the lead findings from depending on the smallest samples."
            )
            columns = st.columns(2)
            min_players = columns[0].number_input(
                "Minimum active players", min_value=1, value=DISCOVER_MIN_PLAYERS, key="discover_min_players",
            )
            min_outcomes = columns[1].number_input(
                "Minimum outcomes", min_value=1, value=DISCOVER_MIN_OUTCOMES, key="discover_min_outcomes",
            )
            st.caption(
                "The benchmark includes all cohort players on the surface, including the country being compared. "
                "Each competitive win or loss counts as one player outcome."
            )
        data = mark_samples(data, min_players=min_players, min_outcomes=min_outcomes)
        with findings_slot:
            _finding_cards(notable_findings(data))
            st.caption(
                f"Current minimum per finding is {min_players:,} active players and {min_outcomes:,} outcomes. "
                "These are display safeguards for descriptive results."
            )

    with st.container(key="discover-answer"):
        _research_answer(data)
    _star_teaser(players, min_players=min_players, min_outcomes=min_outcomes)

    with st.expander("Explore the country-by-surface overview"):
        st.caption("Compare the eight countries with the most observed outcomes. The full matrix is in Surface Atlas.")
        surface_key()
        order = data.groupby("country")["played"].sum().nlargest(8)
        surface_matrix(data.loc[data["country"].isin(order[order.gt(0)].index)], "Surface advantage", SURFACES)
