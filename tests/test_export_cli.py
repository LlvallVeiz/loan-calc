"""Export shape tests + CLI smoke tests (subprocess, real entry point)."""

import csv
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path

from loancalc.amortization import amortization_schedule, extra_payment_analysis
from loancalc.export import (
    amortization_to_csv,
    amortization_to_json,
    savings_to_csv,
    savings_to_json,
)
from loancalc.savings import savings_schedule

ROOT = Path(__file__).resolve().parent.parent


def run_cli(*argv):
    return subprocess.run(
        [sys.executable, "main.py", *argv],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )


class TestCsvExport(unittest.TestCase):
    def test_amortization_csv_shape(self):
        result = amortization_schedule(120_000, 0.06, 12)
        text = amortization_to_csv(result)
        rows = list(csv.reader(io.StringIO(text)))
        self.assertEqual(rows[0], ["month", "payment", "principal", "interest", "balance"])
        self.assertEqual(len(rows), 13)  # header + 12 months
        self.assertEqual(rows[-1][-1], "0.00")  # final balance
        # Principal column sums to the loan principal ($1,200.00).
        principal_sum = sum(float(r[2]) for r in rows[1:])
        self.assertAlmostEqual(principal_sum, 1200.00, places=2)

    def test_savings_csv_yearly_shape(self):
        result = savings_schedule(10_000, 10_000, 0.05, 24)
        rows = list(csv.reader(io.StringIO(savings_to_csv(result, yearly=True))))
        self.assertEqual(rows[0], ["month", "deposit", "interest", "balance"])
        self.assertEqual([r[0] for r in rows[1:]], ["12", "24"])


class TestJsonExport(unittest.TestCase):
    def test_amortization_json_shape(self):
        payload = json.loads(amortization_to_json(amortization_schedule(120_000, 0.06, 12)))
        self.assertEqual(payload["type"], "amortization")
        self.assertEqual(payload["principal_cents"], 120_000)
        self.assertEqual(len(payload["schedule"]), 12)
        self.assertEqual(payload["schedule"][-1]["balance_cents"], 0)
        self.assertEqual(
            sum(r["principal_cents"] for r in payload["schedule"]), 120_000
        )

    def test_extra_payment_json_shape(self):
        payload = json.loads(
            amortization_to_json(extra_payment_analysis(120_000, 0.0, 12, 10_000))
        )
        self.assertEqual(payload["type"], "extra_payment")
        self.assertEqual(payload["payoff_month"], 6)
        self.assertEqual(len(payload["schedule"]), 6)

    def test_savings_json_shape(self):
        payload = json.loads(savings_to_json(savings_schedule(10_000, 5_000, 0.05, 6)))
        self.assertEqual(payload["type"], "savings")
        self.assertEqual(len(payload["schedule"]), 6)
        self.assertEqual(payload["future_value_cents"], payload["schedule"][-1]["balance_cents"])


class TestCliSmoke(unittest.TestCase):
    def test_amortize_table(self):
        proc = run_cli("amortize", "--principal", "100000", "--rate", "6", "--months", "360")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Monthly payment: $599.55", proc.stdout)

    def test_amortize_csv_and_json(self):
        proc = run_cli("amortize", "--principal", "1200", "--rate", "6", "--months", "12",
                       "--format", "csv")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(proc.stdout.startswith("month,payment,principal,interest,balance"))
        self.assertEqual(len(proc.stdout.strip().splitlines()), 13)

        proc = run_cli("amortize", "--principal", "1200", "--rate", "6", "--months", "12",
                       "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["principal_cents"], 120_000)

    def test_payoff(self):
        proc = run_cli("payoff", "--principal", "1200", "--rate", "0", "--months", "12",
                       "--extra", "100")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("payoff month 6", proc.stdout)

    def test_savings_and_target_solver(self):
        proc = run_cli("savings", "--initial", "1000", "--deposit", "200",
                       "--rate", "5", "--months", "120")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Future value:", proc.stdout)

        proc = run_cli("savings", "--target", "1200", "--rate", "0", "--months", "12")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Required monthly deposit", proc.stdout)
        self.assertIn("$100.00", proc.stdout)

    def test_compare(self):
        proc = run_cli("compare", "--balance", "1200", "--old-rate", "0",
                       "--old-months", "12", "--new-rate", "0", "--new-months", "24",
                       "--closing-costs", "120")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Break-even: month 3", proc.stdout)

        proc = run_cli("compare", "--balance", "80000", "--old-rate", "7",
                       "--old-months", "240", "--new-rate", "5.5", "--new-months", "240",
                       "--closing-costs", "3000", "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertGreater(payload["monthly_savings_cents"], 0)

    def test_rate_conversion(self):
        proc = run_cli("rate", "--apr", "12", "--compounds", "12")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("12.682503%", proc.stdout)

        proc = run_cli("rate", "--ear", "12.682503", "--compounds", "12")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("APR 12.000000%", proc.stdout)

    def test_invalid_input_exits_nonzero_with_error(self):
        proc = run_cli("amortize", "--principal", "-100", "--rate", "6", "--months", "12")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)
        self.assertIn("principal", proc.stderr)

        proc = run_cli("amortize", "--principal", "100", "--rate", "6", "--months", "0")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("months", proc.stderr)


if __name__ == "__main__":
    unittest.main()
