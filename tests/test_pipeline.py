"""Automated tests for the penguin ETL pipeline.

Most tests use tests/fixtures/penguins_small.csv, a fixed 7-row sample:
5 valid rows (one missing only sex) and 2 invalid rows (body_mass_g of "NA"
and "abc"), so the expected results can be checked by hand.
"""

import json
from pathlib import Path

import pandas as pd
import pytest

from penguin_etl.pipeline import (
    EXPECTED_COLUMNS,
    SUMMARY_COLUMNS,
    add_body_mass_kg,
    convert_types,
    extract,
    load,
    main,
    reject_invalid_rows,
    run_pipeline,
    summarize_by_species_island,
)

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "penguins_small.csv"

# Hand-computed from the fixture's 5 valid rows, e.g. Adelie/Torgersen is
# (3750 g + 3800 g) / 2 = 3.775 kg.
EXPECTED_SUMMARY = pd.DataFrame(
    {
        "species": ["Adelie", "Adelie", "Gentoo"],
        "island": ["Biscoe", "Torgersen", "Biscoe"],
        "penguin_count": [1, 2, 2],
        "avg_body_mass_kg": [3.4, 3.775, 5.1],
    }
)


# ---------- Extraction ----------


def test_extract_fixture_returns_7_records_with_all_8_columns():
    """Fixture input -> 7 records, the 8 expected columns, "NA" read as missing."""
    raw_df = extract(FIXTURE_PATH)

    assert len(raw_df) == 7
    assert list(raw_df.columns) == EXPECTED_COLUMNS
    assert raw_df.loc[0, "species"] == "Adelie"
    assert raw_df.loc[0, "body_mass_g"] == "3750"
    assert pd.isna(raw_df.loc[5, "body_mass_g"])
    assert pd.isna(raw_df.loc[1, "sex"])


def test_extract_missing_file_raises_file_not_found(tmp_path):
    """Nonexistent input path -> FileNotFoundError naming the path."""
    with pytest.raises(FileNotFoundError, match="does_not_exist.csv"):
        extract(tmp_path / "does_not_exist.csv")


def test_extract_missing_columns_raises_value_error(tmp_path):
    """CSV without body_mass_g and other columns -> ValueError listing them."""
    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text("species,island\nAdelie,Torgersen\n")

    with pytest.raises(ValueError, match="missing expected columns: .*body_mass_g"):
        extract(bad_csv)


# ---------- Transformation ----------


def test_convert_types_makes_numeric_columns_and_coerces_bad_values():
    """Text "3750" -> 3750.0, text "abc" -> NaN, species whitespace trimmed."""
    raw_df = extract(FIXTURE_PATH)
    raw_df.loc[0, "species"] = "  Adelie "

    typed_df = convert_types(raw_df)

    assert pd.api.types.is_numeric_dtype(typed_df["body_mass_g"])
    assert typed_df.loc[0, "body_mass_g"] == 3750
    assert typed_df.loc[0, "bill_length_mm"] == pytest.approx(39.1)
    assert pd.isna(typed_df.loc[6, "body_mass_g"])
    assert typed_df.loc[0, "species"] == "Adelie"


def test_add_body_mass_kg_divides_grams_by_1000():
    """body_mass_g of 3750 and 5200 -> body_mass_kg of 3.75 and 5.2."""
    valid_df = pd.DataFrame({"body_mass_g": [3750.0, 5200.0]})

    enriched_df = add_body_mass_kg(valid_df)

    assert enriched_df["body_mass_kg"].tolist() == pytest.approx([3.75, 5.2])


def test_summarize_counts_and_averages_by_species_and_island():
    """Known kg values -> correct counts, 3-decimal means, sorted species/island."""
    enriched_df = pd.DataFrame(
        {
            "species": ["Gentoo", "Adelie", "Adelie", "Adelie"],
            "island": ["Biscoe", "Torgersen", "Torgersen", "Biscoe"],
            "body_mass_kg": [5.0, 3.75, 3.8, 3.4],
        }
    )

    summary_df = summarize_by_species_island(enriched_df)

    expected = pd.DataFrame(
        {
            "species": ["Adelie", "Adelie", "Gentoo"],
            "island": ["Biscoe", "Torgersen", "Biscoe"],
            "penguin_count": [1, 2, 1],
            "avg_body_mass_kg": [3.4, 3.775, 5.0],
        }
    )
    pd.testing.assert_frame_equal(summary_df, expected)


def test_summarize_rounds_average_to_3_decimals():
    """Masses 3.333 and 3.3334 kg -> average 3.33317 rounded to 3.333."""
    enriched_df = pd.DataFrame(
        {
            "species": ["Adelie", "Adelie"],
            "island": ["Dream", "Dream"],
            "body_mass_kg": [3.333, 3.3334],
        }
    )

    summary_df = summarize_by_species_island(enriched_df)

    assert summary_df.loc[0, "avg_body_mass_kg"] == 3.333


# ---------- Invalid or missing data ----------


def test_reject_invalid_rows_drops_na_and_nonnumeric_mass_keeps_missing_sex():
    """Fixture -> 5 valid, 2 rejected (Chinstrap "NA" and "abc" mass); NA sex kept."""
    typed_df = convert_types(extract(FIXTURE_PATH))

    valid_df, rejected_df = reject_invalid_rows(typed_df)

    assert len(valid_df) == 5
    assert len(rejected_df) == 2
    assert set(rejected_df["species"]) == {"Chinstrap"}
    assert valid_df["sex"].isna().sum() == 1


def test_reject_invalid_rows_drops_zero_negative_mass_and_missing_island():
    """Mass 0, mass -10, and missing island are rejected; one good row is kept."""
    typed_df = pd.DataFrame(
        {
            "species": ["Adelie", "Adelie", "Adelie", "Gentoo"],
            "island": ["Dream", "Dream", None, "Biscoe"],
            "body_mass_g": [0.0, -10.0, 3500.0, 5000.0],
        }
    )

    valid_df, rejected_df = reject_invalid_rows(typed_df)

    assert valid_df["body_mass_g"].tolist() == [5000.0]
    assert len(rejected_df) == 3


# ---------- Loading ----------


def test_load_writes_summary_csv_with_expected_columns_and_values(tmp_path):
    """Summary DataFrame -> penguin_summary.csv that reads back identically."""
    output_dir = tmp_path / "new_output_dir"

    summary_path = load(EXPECTED_SUMMARY, output_dir)

    assert summary_path == output_dir / "penguin_summary.csv"
    saved_df = pd.read_csv(summary_path)
    assert list(saved_df.columns) == SUMMARY_COLUMNS
    pd.testing.assert_frame_equal(saved_df, EXPECTED_SUMMARY)


# ---------- Complete pipeline ----------


def test_run_pipeline_on_fixture_writes_expected_summary_and_metrics(tmp_path):
    """Fixture end to end -> expected 3-row summary and read/rejected/written counts."""
    metrics = run_pipeline(FIXTURE_PATH, tmp_path)

    saved_summary = pd.read_csv(tmp_path / "penguin_summary.csv")
    pd.testing.assert_frame_equal(saved_summary, EXPECTED_SUMMARY)
    assert "Chinstrap" not in saved_summary["species"].values

    saved_metrics = json.loads((tmp_path / "run_metrics.json").read_text())
    assert saved_metrics == metrics
    assert metrics["records_read"] == 7
    assert metrics["records_rejected"] == 2
    assert metrics["records_valid"] == 5
    assert metrics["records_written"] == 3
    assert metrics["elapsed_seconds"] >= 0


def test_main_exits_with_status_1_for_missing_input(tmp_path):
    """CLI with a nonexistent --input -> SystemExit with code 1, no output written."""
    with pytest.raises(SystemExit) as exit_info:
        main(["--input", str(tmp_path / "missing.csv"), "--output-dir", str(tmp_path)])

    assert exit_info.value.code == 1
    assert not (tmp_path / "penguin_summary.csv").exists()
