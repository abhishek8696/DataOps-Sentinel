"""Measure payment ID uniqueness in a CSV file."""

import argparse
import csv
import sys
import tomllib
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_POLICY = PROJECT_DIR / "dataset_policy.toml"
MAX_POLICY_BYTES = 64 * 1024


def validate_criticality(criticality: str) -> None:
    if criticality not in ("high", "standard"):
        raise ValueError("Payment criticality must be 'high' or 'standard'.")


def load_criticality(policy_path: Path) -> str:
    """Read the payments setting before opening the potentially large CSV."""
    with policy_path.open("rb") as file:
        raw_policy = file.read(MAX_POLICY_BYTES + 1)
    if len(raw_policy) > MAX_POLICY_BYTES:
        raise ValueError("Payment policy exceeds the 64 KiB limit.")

    try:
        policy = tomllib.loads(raw_policy.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, RecursionError) as error:
        raise ValueError(f"Invalid TOML or UTF-8 in {policy_path.name}.") from error

    settings = policy.get("criticality")
    if not isinstance(settings, dict) or "payments" not in settings:
        raise ValueError(f"Set payments under [criticality] in {policy_path.name}.")

    criticality = settings["payments"]
    validate_criticality(criticality)
    return criticality


def profile_payments(file_path: Path) -> dict:
    """Count each occurrence of a payment ID after its first as a duplicate."""
    total_records = 0
    unique_payment_ids = set()

    try:
        with file_path.open("r", encoding="utf-8-sig", newline="") as file:
            reader = csv.reader(file, strict=True)
            header = next(reader, [])
            if header.count("payment_id") != 1:
                raise ValueError("Expected exactly one payment_id column in the CSV header.")
            id_column = header.index("payment_id")

            for row in reader:
                if len(row) != len(header):
                    raise ValueError(
                        f"CSV line {reader.line_num}: "
                        f"expected {len(header)} columns, got {len(row)}."
                    )

                payment_id = row[id_column].strip()
                if not payment_id:
                    raise ValueError(f"Missing payment_id on CSV line {reader.line_num}.")

                unique_payment_ids.add(payment_id)
                total_records += 1
    except csv.Error as error:
        raise ValueError(f"Malformed CSV near line {reader.line_num}: {error}.") from error
    except UnicodeDecodeError as error:
        raise ValueError(f"Expected a UTF-8 CSV file: {file_path.name}.") from error

    distinct_payment_ids = len(unique_payment_ids)
    duplicate_records = total_records - distinct_payment_ids
    duplicate_percentage = None
    if total_records > 0:
        duplicate_percentage = round(duplicate_records * 100 / total_records, 2)

    return {
        "total_records": total_records,
        "distinct_payment_ids": distinct_payment_ids,
        "duplicate_records": duplicate_records,
        "duplicate_percentage": duplicate_percentage,
    }


def evaluate_payment_quality(metrics: dict, criticality: str) -> dict:
    """Recommend a publication action without changing the source data."""
    validate_criticality(criticality)

    if metrics["total_records"] == 0:
        action = "PAUSE_UNTIL_ACKNOWLEDGED" if criticality == "high" else "CONTINUE"
        return {
            "status": "WARN",
            "action": action,
            "message": "No payment rows found. Check upstream ingestion.",
        }

    if metrics["duplicate_records"] > 0:
        return {
            "status": "HOLD",
            "action": "PAUSE",
            "message": "Investigate duplicate payment IDs before publication.",
        }

    return {"status": "PASS", "action": "CONTINUE", "message": "Payment IDs are unique."}


def check_payments(file_path: Path, policy_path: Path = DEFAULT_POLICY) -> dict:
    """Profile a payment CSV and apply the configured publication policy."""
    criticality = load_criticality(policy_path)
    metrics = profile_payments(file_path)
    decision = evaluate_payment_quality(metrics, criticality)
    return {"criticality": criticality, "metrics": metrics, "decision": decision}


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check payment ID uniqueness.")
    parser.add_argument("--scenario", required=True, choices=["clean", "duplicate"])
    return parser.parse_args()


def print_report(scenario: str, result: dict) -> None:
    metrics = result["metrics"]
    decision = result["decision"]
    percentage = metrics["duplicate_percentage"]
    rate = "N/A" if percentage is None else f"{percentage:.2f}%"

    print("=" * 50)
    print("DataOps Sentinel - Payment Data Quality Report")
    print("=" * 50)
    print(f"Scenario             : {scenario}")
    print("Dataset              : payments.csv")
    print(f"Criticality          : {result['criticality'].upper()}")
    print(f"Total Records        : {metrics['total_records']:,}")
    print(f"Distinct Payment IDs : {metrics['distinct_payment_ids']:,}")
    print(f"Duplicate Records    : {metrics['duplicate_records']:,}")
    print(f"Duplicate Percentage : {rate}")
    print(f"Quality Status       : {decision['status']}")
    print(f"Action               : {decision['action']}")
    print(decision["message"])


def main() -> int:
    args = parse_arguments()
    file_path = PROJECT_DIR / "data" / "raw" / args.scenario / "payments.csv"

    try:
        result = check_payments(file_path)
    except OSError as error:
        # Keep local user names and absolute paths out of shared CLI logs.
        name = Path(error.filename).name if error.filename else "input file"
        print("Quality Status       : ERROR", file=sys.stderr)
        print(f"Cannot read {name}. Check the file and its permissions.", file=sys.stderr)
        return 2
    except ValueError as error:
        print("Quality Status       : ERROR", file=sys.stderr)
        print(error, file=sys.stderr)
        return 2

    print_report(args.scenario, result)
    # A warning can either pause publication or allow it to continue.
    if result["decision"]["action"] == "CONTINUE":
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
