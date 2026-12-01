"""ETL pipeline for the Palmer Penguins dataset.

Extracts penguin measurements from a CSV file, cleans and validates them,
summarizes body mass by species and island, and writes the summary plus
run metrics to an output directory.
"""

import argparse
import json
import logging
import sys
import time
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

EXPECTED_COLUMNS = [
    "species",
    "island",
    "bill_length_mm",
    "bill_depth_mm",
    "flipper_length_mm",
    "body_mass_g",
    "sex",
    "year",
]
NUMERIC_COLUMNS = [
    "bill_length_mm",
    "bill_depth_mm",
    "flipper_length_mm",
    "body_mass_g",
    "year",
]
# A row without these fields can't be placed in a group or averaged.
REQUIRED_FIELDS = ["species", "island", "body_mass_g"]
SUMMARY_COLUMNS = ["species", "island", "penguin_count", "avg_body_mass_kg"]
SUMMARY_FILENAME = "penguin_summary.csv"
METRICS_FILENAME = "run_metrics.json"


def extract(input_path):
    """Read the penguin CSV and check that all expected columns are present.

    Every column is read as text so that type conversion happens explicitly
    in the transform stage, where bad values can be counted and rejected.
    The literal string "NA" and empty cells are treated as missing.
    """
    input_path = Path(input_path)
    if not input_path.is_file():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    try:
        raw_df = pd.read_csv(
            input_path, dtype=str, na_values=["NA", ""], keep_default_na=False
        )
    except pd.errors.EmptyDataError as error:
        raise ValueError(f"Input file is empty: {input_path}") from error
    except (pd.errors.ParserError, UnicodeDecodeError) as error:
        raise ValueError(f"Could not parse {input_path} as CSV: {error}") from error

    missing_columns = [col for col in EXPECTED_COLUMNS if col not in raw_df.columns]
    if missing_columns:
        raise ValueError(
            f"Input file {input_path} is missing expected columns: "
            f"{', '.join(missing_columns)}"
        )

    logger.info("Extracted %d records from %s", len(raw_df), input_path)
    return raw_df


def convert_types(raw_df):
    """Convert measurement columns to numbers and trim whitespace in text columns.

    Values that can't be parsed as numbers (e.g. "abc") become NaN so the
    validation step can reject them instead of crashing the pipeline.
    """
    typed_df = raw_df.copy()
    for col in ["species", "island", "sex"]:
        typed_df[col] = typed_df[col].str.strip()

    for col in NUMERIC_COLUMNS:
        was_present = typed_df[col].notna()
        typed_df[col] = pd.to_numeric(typed_df[col], errors="coerce")
        unparseable_count = int((was_present & typed_df[col].isna()).sum())
        if unparseable_count:
            logger.warning(
                "Column %s: %d non-numeric value(s) treated as missing",
                col,
                unparseable_count,
            )
    return typed_df


def reject_invalid_rows(typed_df):
    """Split records into valid and rejected sets.

    A record is rejected if species, island, or body_mass_g is missing, or if
    body_mass_g is not positive. Records missing only other fields (such as
    sex) are kept because they still count toward the mass summary.
    """
    is_valid = typed_df[REQUIRED_FIELDS].notna().all(axis=1) & (
        typed_df["body_mass_g"] > 0
    )
    valid_df = typed_df[is_valid].copy()
    rejected_df = typed_df[~is_valid].copy()
    if len(rejected_df):
        logger.warning("Rejected %d invalid record(s)", len(rejected_df))
    return valid_df, rejected_df


def add_body_mass_kg(valid_df):
    """Add a body_mass_kg column computed from body_mass_g."""
    enriched_df = valid_df.copy()
    enriched_df["body_mass_kg"] = enriched_df["body_mass_g"] / 1000
    return enriched_df


def summarize_by_species_island(enriched_df):
    """Count penguins and average body mass (kg, 3 decimals) per species and island."""
    summary_df = (
        enriched_df.groupby(["species", "island"], as_index=False)
        .agg(
            penguin_count=("body_mass_kg", "size"),
            avg_body_mass_kg=("body_mass_kg", "mean"),
        )
        .sort_values(["species", "island"])
        .reset_index(drop=True)
    )
    summary_df["avg_body_mass_kg"] = summary_df["avg_body_mass_kg"].round(3)
    return summary_df[SUMMARY_COLUMNS]


def transform(raw_df):
    """Run all transformation steps and return the summary and rejected count."""
    typed_df = convert_types(raw_df)
    valid_df, rejected_df = reject_invalid_rows(typed_df)
    enriched_df = add_body_mass_kg(valid_df)
    summary_df = summarize_by_species_island(enriched_df)
    logger.info(
        "Transformed %d valid records into %d summary rows",
        len(valid_df),
        len(summary_df),
    )
    return summary_df, len(rejected_df)


def load(summary_df, output_dir):
    """Write the summary table to a CSV file in output_dir and return its path."""
    output_dir = Path(output_dir)
    summary_path = output_dir / SUMMARY_FILENAME
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        summary_df.to_csv(summary_path, index=False)
    except OSError as error:
        raise OSError(f"Could not write summary to {summary_path}: {error}") from error
    logger.info("Wrote %d summary rows to %s", len(summary_df), summary_path)
    return summary_path


def write_metrics(metrics, output_dir):
    """Save run metrics as JSON in output_dir and return the file path."""
    output_dir = Path(output_dir)
    metrics_path = output_dir / METRICS_FILENAME
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        metrics_path.write_text(json.dumps(metrics, indent=2) + "\n")
    except OSError as error:
        raise OSError(f"Could not write metrics to {metrics_path}: {error}") from error
    logger.info("Wrote run metrics to %s", metrics_path)
    return metrics_path


def run_pipeline(input_path, output_dir):
    """Run extract, transform, and load end to end and return the run metrics."""
    start_time = time.perf_counter()

    raw_df = extract(input_path)
    summary_df, rejected_count = transform(raw_df)
    load(summary_df, output_dir)

    metrics = {
        "input_file": str(input_path),
        "records_read": len(raw_df),
        "records_rejected": rejected_count,
        "records_valid": len(raw_df) - rejected_count,
        "records_written": len(summary_df),
        "elapsed_seconds": round(time.perf_counter() - start_time, 4),
    }
    write_metrics(metrics, output_dir)
    logger.info(
        "Run complete: read=%d rejected=%d written=%d elapsed=%.4fs",
        metrics["records_read"],
        metrics["records_rejected"],
        metrics["records_written"],
        metrics["elapsed_seconds"],
    )
    return metrics


def parse_args(argv=None):
    """Parse command-line options for the pipeline."""
    parser = argparse.ArgumentParser(
        description="Summarize Palmer Penguins body mass by species and island."
    )
    parser.add_argument(
        "--input",
        default="data/penguins.csv",
        help="Path to the input CSV file (default: data/penguins.csv)",
    )
    parser.add_argument(
        "--output-dir",
        default="output",
        help="Directory for penguin_summary.csv and run_metrics.json (default: output)",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity (default: INFO)",
    )
    return parser.parse_args(argv)


def main(argv=None):
    """Parse arguments, configure logging, and run the pipeline; exit 1 on failure."""
    args = parse_args(argv)
    logging.basicConfig(
        level=args.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        run_pipeline(args.input, args.output_dir)
    except (FileNotFoundError, ValueError, OSError) as error:
        logger.error("Pipeline failed: %s", error)
        sys.exit(1)


if __name__ == "__main__":
    main()
