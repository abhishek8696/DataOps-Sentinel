"""Day 1 payment checks using only temporary synthetic inputs."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from profile_payments import check_payments, evaluate_payment_quality, profile_payments


class PaymentProfileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.csv_path = Path(folder.name) / "payments.csv"

    def profile(self, csv_text):
        self.csv_path.write_text(csv_text, encoding="utf-8")
        return profile_payments(self.csv_path)

    def test_unique_ids(self):
        metrics = self.profile("payment_id\nP1\nP2\nP3\n")
        self.assertEqual(metrics, {
            "total_records": 3,
            "distinct_payment_ids": 3,
            "duplicate_records": 0,
            "duplicate_percentage": 0.0,
        })

    def test_one_repeated_id(self):
        metrics = self.profile("payment_id\nP1\nP2\nP1\n")
        self.assertEqual(metrics["duplicate_records"], 1)

    def test_id_appearing_three_times(self):
        metrics = self.profile("payment_id\nP1\nP1\nP2\nP1\n")
        self.assertEqual(metrics["duplicate_records"], 2)

    def test_multiple_repeated_ids(self):
        metrics = self.profile("payment_id\nP1\nP1\nP1\nP2\nP2\nP3\n")
        self.assertEqual(metrics["duplicate_records"], 3)
        self.assertEqual(metrics["duplicate_percentage"], 50.0)

    def test_single_payment(self):
        metrics = self.profile("payment_id\nP1\n")
        self.assertEqual(metrics["duplicate_records"], 0)

    def test_all_ids_identical(self):
        metrics = self.profile("payment_id\nP1\nP1\nP1\nP1\n")
        self.assertEqual(metrics["duplicate_records"], 3)

    def test_percentage_rounds_to_two_places(self):
        metrics = self.profile("payment_id\nP1\nP1\nP2\n")
        self.assertEqual(metrics["duplicate_percentage"], 33.33)

    def test_surrounding_spaces_are_ignored(self):
        metrics = self.profile("payment_id\n P1 \nP1\n")
        self.assertEqual(metrics["duplicate_records"], 1)

    def test_ids_are_case_sensitive(self):
        metrics = self.profile("payment_id\nP1\np1\n")
        self.assertEqual(metrics["distinct_payment_ids"], 2)

    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            profile_payments(self.csv_path)

    def test_empty_file(self):
        with self.assertRaisesRegex(ValueError, "header"):
            self.profile("")

    def test_header_only(self):
        metrics = self.profile("payment_id,order_id\n")
        self.assertEqual(metrics["total_records"], 0)
        self.assertEqual(metrics["duplicate_records"], 0)
        self.assertIsNone(metrics["duplicate_percentage"])

    def test_missing_required_header(self):
        with self.assertRaisesRegex(ValueError, "payment_id"):
            self.profile("order_id\nO1\n")

    def test_duplicate_required_header(self):
        with self.assertRaisesRegex(ValueError, "payment_id"):
            self.profile("payment_id,payment_id\nP1,P2\n")

    def test_blank_id(self):
        with self.assertRaisesRegex(ValueError, "payment_id on CSV line 3"):
            self.profile("payment_id,order_id\nP1,O1\n,O2\n")

    def test_whitespace_only_id(self):
        with self.assertRaisesRegex(ValueError, "payment_id on CSV line 2"):
            self.profile("payment_id\n   \n")

    def test_extra_field(self):
        with self.assertRaisesRegex(ValueError, "line 2: expected 2 columns, got 3"):
            self.profile("payment_id,order_id\nP1,O1,extra\n")

    def test_missing_field_even_when_id_present(self):
        with self.assertRaisesRegex(ValueError, "line 2: expected 2 columns, got 1"):
            self.profile("payment_id,order_id\nP1\n")

    def test_unclosed_quote(self):
        with self.assertRaisesRegex(ValueError, "Malformed CSV near line 2"):
            self.profile('payment_id,order_id\n"P1,O1\n')

    def test_extra_declared_columns_and_quoted_commas(self):
        metrics = self.profile('note,payment_id\n"first, payment",P1\nsecond,P2\n')
        self.assertEqual(metrics["distinct_payment_ids"], 2)

    def test_invalid_encoding(self):
        self.csv_path.write_bytes(b"payment_id\n\xff\n")
        with self.assertRaisesRegex(ValueError, "UTF-8"):
            profile_payments(self.csv_path)


class PaymentPolicyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.csv_path = Path(folder.name) / "payments.csv"
        self.policy_path = Path(folder.name) / "dataset_policy.toml"
        self.csv_path.write_text("payment_id\n", encoding="utf-8")

    def check_with_policy(self, policy):
        self.policy_path.write_text(policy, encoding="utf-8")
        return check_payments(self.csv_path, self.policy_path)

    def test_unique_payments_pass(self):
        self.csv_path.write_text("payment_id\nP1\nP2\n", encoding="utf-8")
        for level in ("high", "standard"):
            result = self.check_with_policy(f'[criticality]\npayments = "{level}"')
            self.assertEqual(result["criticality"], level)
            self.assertEqual(result["decision"]["status"], "PASS")
            self.assertEqual(result["decision"]["action"], "CONTINUE")

    def test_duplicates_always_hold(self):
        self.csv_path.write_text("payment_id\nP1\nP1\n", encoding="utf-8")
        for level in ("high", "standard"):
            result = self.check_with_policy(f'[criticality]\npayments = "{level}"')
            self.assertEqual(result["decision"]["status"], "HOLD")
            self.assertEqual(result["decision"]["action"], "PAUSE")

    def test_rounded_zero_does_not_hide_a_duplicate(self):
        metrics = {
            "total_records": 100_000,
            "duplicate_records": 1,
            "duplicate_percentage": 0.0,
        }
        decision = evaluate_payment_quality(metrics, "standard")
        self.assertEqual(decision["status"], "HOLD")

    def test_high_criticality_warning(self):
        result = self.check_with_policy('[criticality]\npayments = "high"')
        decision = result["decision"]
        self.assertEqual(decision["status"], "WARN")
        self.assertEqual(decision["action"], "PAUSE_UNTIL_ACKNOWLEDGED")
        self.assertIn("upstream", decision["message"])

    def test_standard_criticality_warning(self):
        result = self.check_with_policy('[criticality]\npayments = "standard"')
        self.assertEqual(result["decision"]["status"], "WARN")
        self.assertEqual(result["decision"]["action"], "CONTINUE")

    def test_unknown_criticality(self):
        with self.assertRaisesRegex(ValueError, "high.*standard"):
            self.check_with_policy('[criticality]\npayments = "low"')

    def test_missing_policy_file(self):
        with self.assertRaises(FileNotFoundError):
            check_payments(self.csv_path, self.policy_path)

    def test_missing_policy_setting(self):
        for policy in ("", "[criticality]", 'criticality = "high"'):
            with self.subTest(policy=policy):
                with self.assertRaisesRegex(ValueError, "payments.*criticality"):
                    self.check_with_policy(policy)

    def test_malformed_toml(self):
        with self.assertRaisesRegex(ValueError, "Invalid TOML"):
            self.check_with_policy("[criticality")

    def test_oversized_policy_rejected_before_parsing(self):
        policy = '[criticality]\npayments = "high"\n#' + "x" * 65536
        with self.assertRaisesRegex(ValueError, "64 KiB"):
            self.check_with_policy(policy)


class PaymentCliTests(unittest.TestCase):
    def setUp(self):
        # Give the real CLI its own project directory, separate from the user's data.
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.script = self.root / "profile_payments.py"
        shutil.copyfile(Path(__file__).resolve().parents[1] / self.script.name, self.script)
        self.policy = self.root / "dataset_policy.toml"
        self.policy.write_text('[criticality]\npayments = "high"', encoding="utf-8")
        self.raw = self.root / "data" / "raw"
        self.raw.mkdir(parents=True)

    def run_cli(self, scenario, csv_text=None):
        if csv_text is not None:
            folder = self.raw / scenario
            folder.mkdir()
            (folder / "payments.csv").write_bytes(csv_text.encode("utf-8"))
        return subprocess.run(
            [sys.executable, str(self.script), "--scenario", scenario],
            cwd=self.raw,
            capture_output=True,
            text=True,
            timeout=15,
        )

    def test_clean_exit_zero(self):
        run = self.run_cli("clean", "payment_id\nP1\nP2\n")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("PASS", run.stdout)
        self.assertIn("0.00%", run.stdout)
        self.assertEqual(run.stderr, "")

    def test_duplicate_exit_one(self):
        run = self.run_cli("duplicate", "payment_id\nP1\nP1\n")
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("HOLD", run.stdout)
        self.assertIn("50.00%", run.stdout)

    def test_unsupported_scenario(self):
        run = self.run_cli("unsupported", "payment_id\nP1\n")
        self.assertEqual(run.returncode, 2)
        self.assertIn("invalid choice", run.stderr)

    def test_high_warning_exit_one(self):
        run = self.run_cli("clean", "payment_id\n")
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("WARN", run.stdout)
        self.assertIn("PAUSE_UNTIL_ACKNOWLEDGED", run.stdout)
        self.assertIn("N/A", run.stdout)

    def test_standard_warning_exit_zero(self):
        self.policy.write_text('[criticality]\npayments = "standard"', encoding="utf-8")
        run = self.run_cli("clean", "payment_id\n")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("STANDARD", run.stdout)
        self.assertIn("WARN", run.stdout)
        self.assertIn("CONTINUE", run.stdout)

    def test_invalid_input_exit_two(self):
        run = self.run_cli("clean", "order_id\nO1\n")
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stdout, "")
        self.assertIn("ERROR", run.stderr)
        self.assertIn("payment_id", run.stderr)
        self.assertNotIn("Traceback", run.stderr)

    def test_missing_csv_does_not_expose_local_path(self):
        run = self.run_cli("clean")
        self.assertEqual(run.returncode, 2)
        self.assertIn("payments.csv", run.stderr)
        self.assertNotIn(str(self.root), run.stderr)

    def test_invalid_row_does_not_expose_record_contents(self):
        run = self.run_cli("clean", "payment_id\nP1,synthetic-private-value\n")
        self.assertEqual(run.returncode, 2)
        self.assertIn("line 2", run.stderr)
        self.assertNotIn("synthetic-private-value", run.stdout + run.stderr)

    def test_input_files_unchanged(self):
        source = "payment_id\nP1\nP1\n"
        policy_before = self.policy.read_bytes()
        run = self.run_cli("duplicate", source)
        self.assertEqual(run.returncode, 1, run.stderr)
        path = self.raw / "duplicate" / "payments.csv"
        self.assertEqual(path.read_bytes(), source.encode("utf-8"))
        self.assertEqual(self.policy.read_bytes(), policy_before)
