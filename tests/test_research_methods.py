import pandas as pd
from streamlit.testing.v1 import AppTest

from analytics import normalize
from conftest import PLAYER_COLUMNS
from research_methods import rank_direction, sensitivity_summary, study_observations


def band_frame(gaps, ranges, samples=None):
    return pd.DataFrame({
        "band": ["Top 20", "Ranks 21–50", "Ranks 51–100"][:len(gaps)],
        "advantage_pp": gaps,
        "sensitivity_low": [low for low, _ in ranges],
        "sensitivity_high": [high for _, high in ranges],
        "sample": samples or ["Meets minimum"] * len(gaps),
    })


def test_rank_narrative_distinguishes_reversal_persistence_and_sparse_bands():
    evidence = band_frame([12, -6, 0], [(8, 16), (-9, -4), (0, 0)])
    statement = rank_direction(evidence)
    assert "reverses" in statement
    assert "Top 20" in statement and "Ranks 21–50" in statement

    evidence["advantage_pp"] = [-9, -3, -4]
    assert "stays below" in rank_direction(evidence)
    evidence["sample"] = ["Meets minimum", "Low sample", "No outcomes"]
    assert "At least two rank bands" in rank_direction(evidence)


def test_sensitivity_detects_actual_sign_reversal_even_without_interval_crossing_zero():
    evidence = band_frame([3, -4], [(-9, -2), (-5, -1)])
    assert "can change the direction" in sensitivity_summary(evidence)
    assert "Top 20" in sensitivity_summary(evidence)

    evidence.loc[0, ["sensitivity_low", "sensitivity_high"]] = [0, 4]
    assert "can bring the country and cohort to parity" in sensitivity_summary(evidence)
    evidence.loc[0, ["sensitivity_low", "sensitivity_high"]] = [1, 4]
    assert "holds under every tested removal in 2 bands" in sensitivity_summary(evidence)
    evidence["sensitivity_low"] = None
    assert "do not support a leave-one-player-out range" in sensitivity_summary(evidence)


def test_research_conclusion_counts_eligible_results_from_view_data():
    rows = [
        (i, f"Fixture {i}", "USA" if i < 4 else "ESP", i, "Clay", 8 if i < 4 else 2, 2 if i < 4 else 8)
        for i in range(1, 7)
    ]
    players = normalize(rows, PLAYER_COLUMNS, player=True)
    observation = study_observations(players, None)
    assert "2 country–surface groups met the minimums" in observation
    assert "above the benchmark in 1 group and below it in 1" in observation
    assert "3 active players and 30 outcomes" in observation

    assert "do not support any country–surface comparison" in study_observations(players.iloc[:2], None)
    assert "Connect the study data" in study_observations(None, None)


def test_offline_methodology_discloses_unverified_classification_details():
    app = AppTest.from_string(
        "from research_methods import methodology\nmethodology()\n"
    ).run()
    assert not app.exception
    assert [item.value for item in app.subheader] == [
        "Data sources", "Fixed cohort", "Data engineering", "Statistical measures", "Limitations", "Research Conclusion",
    ]
    assert any("numerical cutoff" in item.value for item in app.caption)
    editorial_html = "\n".join(element.proto.body for element in app.get("html"))
    assert "Research question" in editorial_html
    assert "Read-only query definitions" in editorial_html
    assert "Sporting nationality" in editorial_html
    assert "Birthplace, upbringing, and training location require separate evidence" in editorial_html
    assert any("Causal claims" in item.value for item in app.markdown)
    sample_rationale = next(item.value for item in app.caption if "display safeguards" in item.value)
    assert "3 active players and 30 outcomes" in sample_rationale
    assert "2 active players and 10 outcomes" in sample_rationale
    measures = next(item.value for item in app.markdown if "Research Lab sensitivity" in item.value)
    assert "at least three active focal players" in measures
    assert "The rate change requires both scenarios to qualify" in measures


def test_rank_panel_renders_a_chart_and_preserves_within_band_samples():
    app = AppTest.from_string("""
from analytics import normalize
from research_methods import research_lab

rows = [
    (1, "A", "CAN", 4, "Clay", 6, 4),
    (2, "B", "CAN", 8, "Clay", 7, 3),
    (3, "C", "CAN", 16, "Clay", 8, 2),
    (4, "D", "USA", 20, "Clay", 4, 6),
]
fields = ("player_id", "player", "country", "rank", "surface", "wins", "losses")
research_lab(normalize(rows, fields, player=True))
""").run()
    assert not app.exception
    assert len(app.get("vega_lite_chart") or app.get("arrow_vega_lite_chart")) == 1
    assert app.dataframe[0].value["Sample"].tolist() == ["Meets minimum", "No outcomes", "No outcomes"]
    assert app.dataframe[0].value.loc[0, "Country outcomes"] == 30
    assert app.dataframe[0].value.loc[0, "Cohort outcomes"] == 40
    assert any("Confidence intervals" in item.value for item in app.caption)
    editorial_html = "\n".join(element.proto.body for element in app.get("html"))
    assert "Would removing one player change the result?" in editorial_html
    assert "1 of 3 bands meet minimums" in editorial_html
