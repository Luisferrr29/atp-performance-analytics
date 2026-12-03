"""Calculations over fixed-cohort player and nationality surface records."""

import pandas as pd

SURFACES = ("Clay", "Grass", "Faster Hard", "Slower Hard")


class DataContractError(ValueError):
    """A database view did not meet the dashboard's input contract."""


def normalize(rows, columns, *, player=False):
    frame = pd.DataFrame(rows, columns=columns)
    for field in ("country", "surface"):
        frame[field] = _required_text(frame, field)
    frame["country"] = frame["country"].str.upper()
    if not frame["surface"].isin(SURFACES).all():
        raise DataContractError("A view contains an unrecognized surface category.")

    for field in ("wins", "losses"):
        frame[field] = _integer(frame, field, minimum=0)
    if player:
        frame["player_id"] = _required_text(frame, "player_id")
        frame["player"] = _required_text(frame, "player")
        frame["rank"] = _integer(frame, "rank", minimum=1)
        cohort = frame[["player_id", "player", "country", "rank"]].drop_duplicates()
        if (
            frame["rank"].gt(100).any()
            or cohort["player_id"].duplicated().any()
            or cohort["rank"].duplicated().any()
        ):
            raise DataContractError("The player view must use consistent January 6 cohort ranks from 1 to 100.")

    keys = ["player_id", "surface"] if player else ["country", "surface"]
    if frame.duplicated(keys).any():
        raise DataContractError("A view contains more than one row per entity and surface.")
    return with_rates(frame)


def _required_text(frame, field):
    values = frame[field].astype("string").str.strip()
    if (values.isna() | values.eq("")).any():
        raise DataContractError(f"A view contains a missing {field} value.")
    return values


def _integer(frame, field, *, minimum):
    values = pd.to_numeric(frame[field], errors="coerce")
    if not (values.ge(minimum) & values.mod(1).eq(0)).all():
        raise DataContractError(f"A view contains invalid {field} values.")
    return values.astype("int64")


def with_rates(frame):
    result = frame.copy()
    result["played"] = result["wins"] + result["losses"]
    result["win_rate"] = result["wins"].div(result["played"].where(result["played"] > 0))
    return result


def summarize(frame, by):
    counts = frame.groupby(by, as_index=False, dropna=False)[["wins", "losses"]].sum()
    return with_rates(counts)


def filter_players(frame, players, countries, surfaces, ranks):
    keep = frame["surface"].isin(surfaces) & frame["rank"].between(*ranks)
    if players:
        keep &= frame["player_id"].isin(players)
    if countries:
        keep &= frame["country"].isin(countries)
    return frame.loc[keep].copy()


def nationality_breakdown(player_rows, nationality_rows, *, player_subset):
    calculated = summarize(player_rows, ["country", "surface"])
    if player_subset:
        return calculated, False

    # A nationality aggregate may include walkovers or a different cohort.
    # Check its competitive outcomes against the confirmed player view before using it.
    fields = ["wins", "losses"]
    keys = ["country", "surface"]
    active = calculated.loc[calculated["played"] > 0]
    reported = nationality_rows.loc[nationality_rows["played"] > 0]
    left = active.set_index(keys)[fields].sort_index()
    right = reported.set_index(keys)[fields].sort_index()
    if not left.equals(right):
        return calculated, True
    return nationality_rows, False


def outcome_summary(player_rows, by):
    """Aggregate competitive outcomes and count distinct players with a result."""
    totals = summarize(player_rows, by)
    active = (
        player_rows.loc[player_rows["played"] > 0]
        .groupby(by, as_index=False)["player_id"]
        .nunique()
        .rename(columns={"player_id": "active_players"})
    )
    totals = totals.merge(active, on=by, how="left")
    totals["active_players"] = totals["active_players"].fillna(0).astype(int)
    return totals


def country_surface_results(player_rows, nationality_rows=None, *, surfaces=SURFACES):
    """Build a complete country × surface grid within a ranking scope.

    Pass the nationality view only for the full rank range. The weighted surface
    benchmark includes all countries in player_rows, including the country of interest.
    """
    keys = ["country", "surface"]
    scoped = player_rows.loc[player_rows["surface"].isin(surfaces)]
    counts = outcome_summary(scoped, keys)
    mismatch = False
    if nationality_rows is not None:
        reported, mismatch = nationality_breakdown(
            scoped, nationality_rows.loc[nationality_rows["surface"].isin(surfaces)],
            player_subset=False,
        )
        counts = reported.merge(counts[keys + ["active_players"]], on=keys, how="left")

    grid = pd.MultiIndex.from_product(
        [player_rows["country"].drop_duplicates().sort_values(), surfaces], names=keys
    ).to_frame(index=False)
    results = grid.merge(counts[keys + ["wins", "losses", "active_players"]], on=keys, how="left")
    for field in ("wins", "losses", "active_players"):
        results[field] = results[field].fillna(0).astype(int)
    results = with_rates(results)

    baseline = summarize(scoped, "surface")[["surface", "win_rate", "played"]].rename(
        columns={"win_rate": "cohort_rate", "played": "cohort_outcomes"}
    )
    results = results.merge(baseline, on="surface", how="left")
    results["cohort_outcomes"] = results["cohort_outcomes"].fillna(0).astype(int)
    results["advantage_pp"] = (results["win_rate"] - results["cohort_rate"]) * 100
    return results, mismatch


def mark_samples(frame, *, min_players, min_outcomes):
    """Keep sparse observations visible without treating them as comparisons."""
    result = frame.copy()
    eligible = result["active_players"].ge(min_players) & result["played"].ge(min_outcomes)
    result["sample"] = "Low sample"
    result.loc[eligible, "sample"] = "Meets minimum"
    result.loc[result["played"].eq(0), "sample"] = "No outcomes"
    return result


def surface_findings(frame):
    """Return the largest positive and negative gaps among eligible cells."""
    eligible = frame.loc[frame["sample"].eq("Meets minimum")]
    leaders = []
    for sign in (1, -1):
        candidates = eligible.loc[eligible["advantage_pp"].mul(sign).gt(1e-9)]
        if not candidates.empty:
            leaders.append(candidates.sort_values(
                ["advantage_pp", "played", "country", "surface"],
                ascending=[sign < 0, False, True, True],
            ).iloc[0])
    return leaders


RANK_BANDS = {
    "Top 20": (1, 20),
    "Ranks 21–50": (21, 50),
    "Ranks 51–100": (51, 100),
}


def player_surface_results(player_rows, player_ids, surfaces, *, leave_one_out=False):
    """Compare each player with country and cohort benchmarks in the filtered scope.

    When requested, exclude each focal player's own outcomes from their country
    benchmark independently. The cohort benchmark always uses the full scope.
    """
    profiles = player_rows.loc[player_rows["player_id"].isin(player_ids), ["player_id", "player", "country", "rank"]]
    profiles = profiles.drop_duplicates()
    selected = profiles.merge(pd.DataFrame({"surface": list(surfaces)}), how="cross")
    fields = ["player_id", "surface", "wins", "losses"]
    results = selected.merge(player_rows[fields], on=["player_id", "surface"], how="left")
    results[["wins", "losses"]] = results[["wins", "losses"]].fillna(0).astype(int)
    results = with_rates(results)
    benchmarks, _ = country_surface_results(player_rows, surfaces=surfaces)
    components = benchmarks.rename(columns={
        "wins": "country_wins", "played": "country_outcomes", "active_players": "country_players",
    })
    results = results.merge(
        components[["country", "surface", "country_wins", "country_outcomes",
                    "country_players", "cohort_outcomes", "cohort_rate"]],
        on=["country", "surface"], how="left",
    )
    if leave_one_out:
        results["country_wins"] -= results["wins"]
        results["country_outcomes"] -= results["played"]
        results["country_players"] -= results["played"].gt(0).astype(int)
    denominator = results["country_outcomes"].where(results["country_outcomes"] > 0)
    results["country_rate"] = results["country_wins"].div(denominator)
    return results.drop(columns="country_wins").sort_values("rank", kind="stable")


def specialization_range(frame):
    """Spread in eligible cohort-relative rates, expressed in percentage points."""
    rates = frame.loc[frame["sample"].eq("Meets minimum"), "advantage_pp"].dropna()
    if len(rates) < 2:
        return None
    return rates.max() - rates.min()


def country_comparison(
    player_rows, country_a, country_b, surface, *, min_players, min_outcomes, reference_rows=None,
):
    """Compare two countries' observed results against the chosen surface reference."""
    data, _ = country_surface_results(player_rows, surfaces=(surface,))
    rows = data.set_index("country").reindex([country_a, country_b]).reset_index()
    rows["surface"] = surface
    for field in ("wins", "losses", "played", "active_players"):
        rows[field] = rows[field].fillna(0).astype(int)
    reference = player_rows if reference_rows is None else reference_rows
    reference = reference.loc[reference["surface"].eq(surface)]
    cohort_outcomes = int(reference["played"].sum())
    rows["cohort_outcomes"] = cohort_outcomes
    rows["cohort_rate"] = reference["wins"].sum() / cohort_outcomes if cohort_outcomes else float("nan")
    rows["advantage_pp"] = (rows["win_rate"] - rows["cohort_rate"]) * 100
    rows = mark_samples(rows, min_players=min_players, min_outcomes=min_outcomes)
    if rows["sample"].eq("Meets minimum").all():
        return rows, (rows["win_rate"].iloc[0] - rows["win_rate"].iloc[1]) * 100
    return rows, None


def rank_band_evidence(player_rows, country, surface, *, min_players, min_outcomes):
    """Evaluate within-band gaps and their sensitivity to each focal player."""
    results = []
    on_surface = player_rows.loc[player_rows["surface"].eq(surface)]
    for band, bounds in RANK_BANDS.items():
        cohort = on_surface.loc[on_surface["rank"].between(*bounds)]
        focal = cohort.loc[cohort["country"].eq(country) & cohort["played"].gt(0)]
        wins, played = int(focal["wins"].sum()), int(focal["played"].sum())
        cohort_wins, cohort_played = int(cohort["wins"].sum()), int(cohort["played"].sum())
        win_rate = wins / played if played else float("nan")
        cohort_rate = cohort_wins / cohort_played if cohort_played else float("nan")
        result = {
            "band": band, "active_players": len(focal), "wins": wins, "losses": played - wins,
            "played": played, "cohort_outcomes": cohort_played, "win_rate": win_rate,
            "cohort_rate": cohort_rate, "advantage_pp": (win_rate - cohort_rate) * 100,
            "sensitivity_low": float("nan"), "sensitivity_high": float("nan"),
        }
        remaining = played - focal["played"]
        if len(focal) >= max(min_players, 3) and played >= min_outcomes and remaining.ge(min_outcomes).all():
            # The focal country is part of the comparison cohort, so remove each player's
            # outcomes from both rates. The underlying views do not identify paired matches.
            reduced_country = (wins - focal["wins"]) / remaining
            reduced_cohort = (cohort_wins - focal["wins"]) / (cohort_played - focal["played"])
            gaps = (reduced_country - reduced_cohort) * 100
            result["sensitivity_low"] = gaps.min()
            result["sensitivity_high"] = gaps.max()
        results.append(result)
    return mark_samples(pd.DataFrame(results), min_players=min_players, min_outcomes=min_outcomes)
