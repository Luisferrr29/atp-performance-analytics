"""Descriptive country results with and without one cohort player."""

import pandas as pd

from analytics import SURFACES, mark_samples, outcome_summary, with_rates


def exclude_player(player_rows, country, player_id):
    """Remove only the focal player's rows from a snapshot of the selected scope."""
    focal = player_rows["country"].eq(country) & player_rows["player_id"].eq(player_id)
    return player_rows.loc[~focal.fillna(False)].copy()


def _outcomes_by_surface(rows, surfaces, *, min_players, min_outcomes):
    # Reuse the same weighted aggregation for the full sample and for each surface.
    total = "All surfaces"
    combined = pd.concat([rows, rows.assign(surface=total)], ignore_index=True)
    counts = (
        outcome_summary(combined, "surface")
        .set_index("surface")[["wins", "losses", "active_players"]]
        .reindex([total, *surfaces], fill_value=0)
    )
    return mark_samples(with_rates(counts), min_players=min_players, min_outcomes=min_outcomes)


def star_player_impact(player_rows, country, player_id, *, min_players, min_outcomes, surfaces=SURFACES):
    """Return an overall comparison and a per-surface frame for a focal country.

    Active players have at least one competitive outcome in the scope. The
    original observed rate remains visible with qualification. The adjusted
    rate requires both sample minimums, and a change requires both samples
    to qualify. Shares use the original number of wins as the denominator.
    """
    focal = player_rows.loc[player_rows["country"].eq(country) & player_rows["surface"].isin(surfaces)]
    before = _outcomes_by_surface(focal, surfaces, min_players=min_players, min_outcomes=min_outcomes)
    after = _outcomes_by_surface(
        exclude_player(focal, country, player_id), surfaces,
        min_players=min_players, min_outcomes=min_outcomes,
    )
    after["win_rate"] = after["win_rate"].where(after["sample"].eq("Meets minimum"))
    result = before.add_prefix("before_").join(after.add_prefix("after_"))
    result["change_pp"] = (
        (after["win_rate"] - before["win_rate"]) * 100
    ).where(before["sample"].eq("Meets minimum"))
    result["player_wins"] = before["wins"] - after["wins"]
    result["win_share"] = result["player_wins"].div(before["wins"].where(before["wins"] > 0))
    return result.iloc[0], result.iloc[1:].rename_axis("surface").reset_index()
