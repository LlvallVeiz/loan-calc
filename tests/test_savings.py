"""Savings growth, required-deposit solver, and APR/EAR tests."""

import unittest
from decimal import ROUND_HALF_EVEN, Decimal

from loancalc.savings import (
    apr_to_ear,
    ear_to_apr,
    future_value_closed_form_cents,
    required_monthly_deposit_cents,
    savings_schedule,
)


def independent_fv(initial_cents, deposit_cents, annual_rate, months):
    """Re-derive FV with an independent loop using the documented policy:
    interest = round_half_even(balance * r) each month, then deposit."""
    r = Decimal(str(annual_rate)) / Decimal(12)
    balance = initial_cents
    for _ in range(months):
        interest = int((Decimal(balance) * r).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))
        balance += interest + deposit_cents
    return balance


class TestSavingsSchedule(unittest.TestCase):
    def test_hand_computed_three_months(self):
        # $100.00 at 12%/yr (1%/mo), no deposits:
        # m1: +100 -> 10100; m2: +101 -> 10201; m3: +102 (102.01) -> 10303.
        result = savings_schedule(10_000, 0, 0.12, 3)
        self.assertEqual([row.balance_cents for row in result.schedule], [10_100, 10_201, 10_303])
        self.assertEqual(result.future_value_cents, 10_303)
        self.assertEqual(result.total_interest_cents, 303)

    def test_matches_independent_loop_exactly(self):
        result = savings_schedule(100_000, 25_000, 0.05, 120)
        self.assertEqual(
            result.future_value_cents, independent_fv(100_000, 25_000, 0.05, 120)
        )

    def test_matches_closed_form_within_a_few_cents(self):
        # Per-period rounding may drift a few cents from the closed form.
        sim = savings_schedule(100_000, 10_000, 0.12, 12).future_value_cents
        closed = future_value_closed_form_cents(100_000, 10_000, 0.12, 12)
        self.assertLessEqual(abs(sim - closed), 5)

    def test_closed_form_zero_rate_exact(self):
        self.assertEqual(future_value_closed_form_cents(50_000, 10_000, 0.0, 12), 170_000)
        result = savings_schedule(50_000, 10_000, 0.0, 12)
        self.assertEqual(result.future_value_cents, 170_000)
        self.assertEqual(result.total_interest_cents, 0)
        self.assertEqual(result.total_deposits_cents, 120_000)

    def test_totals_consistent(self):
        result = savings_schedule(20_000, 5_000, 0.06, 36)
        self.assertEqual(
            result.future_value_cents,
            result.initial_cents + result.total_deposits_cents + result.total_interest_cents,
        )
        self.assertEqual(
            result.total_interest_cents,
            sum(row.interest_cents for row in result.schedule),
        )
        self.assertEqual(len(result.schedule), 36)

    def test_deposit_earns_interest_from_next_month(self):
        # Month 1: interest on initial only (deposit lands at month-end).
        result = savings_schedule(10_000, 10_000, 0.12, 1)
        self.assertEqual(result.schedule[0].interest_cents, 100)
        self.assertEqual(result.future_value_cents, 20_100)


class TestRequiredDeposit(unittest.TestCase):
    def test_zero_rate_exact(self):
        # $1,200 target in 12 months at 0% from $0 -> $100.00/month.
        self.assertEqual(required_monthly_deposit_cents(120_000, 0, 0.0, 12), 10_000)

    def test_solver_is_exact_minimum_under_rounding(self):
        target = 5_000_000  # $50,000
        deposit = required_monthly_deposit_cents(target, 100_000, 0.05, 120)
        reached = savings_schedule(100_000, deposit, 0.05, 120).future_value_cents
        one_less = savings_schedule(100_000, deposit - 1, 0.05, 120).future_value_cents
        self.assertGreaterEqual(reached, target)
        self.assertLess(one_less, target)

    def test_already_reached_returns_zero(self):
        self.assertEqual(required_monthly_deposit_cents(10_000, 20_000, 0.05, 12), 0)


class TestRateConversion(unittest.TestCase):
    def test_apr12_monthly_to_ear(self):
        # (1.01)^12 - 1 = 0.12682503013196977...
        ear = apr_to_ear(0.12, 12)
        self.assertAlmostEqual(ear, 1.01**12 - 1, places=12)
        self.assertAlmostEqual(ear * 100, 12.682503, places=6)

    def test_ear_to_apr_inverse(self):
        ear = apr_to_ear(0.12, 12)
        self.assertAlmostEqual(ear_to_apr(ear, 12), 0.12, places=12)

    def test_round_trip_various_frequencies(self):
        for m in (1, 2, 4, 12, 365):
            with self.subTest(m=m):
                self.assertAlmostEqual(ear_to_apr(apr_to_ear(0.08, m), m), 0.08, places=12)

    def test_annual_compounding_ear_equals_apr(self):
        self.assertAlmostEqual(apr_to_ear(0.07, 1), 0.07, places=15)

    def test_negative_rates_rejected(self):
        with self.assertRaises(ValueError):
            apr_to_ear(-0.01, 12)
        with self.assertRaises(ValueError):
            ear_to_apr(-0.01, 12)
        with self.assertRaises(ValueError):
            apr_to_ear(0.12, 0)


class TestSavingsValidation(unittest.TestCase):
    def test_negative_initial_rejected(self):
        with self.assertRaises(ValueError):
            savings_schedule(-1, 100, 0.05, 12)

    def test_negative_deposit_rejected(self):
        with self.assertRaises(ValueError):
            savings_schedule(0, -100, 0.05, 12)

    def test_negative_rate_rejected(self):
        with self.assertRaises(ValueError):
            savings_schedule(0, 100, -0.05, 12)

    def test_zero_months_rejected(self):
        with self.assertRaises(ValueError):
            savings_schedule(0, 100, 0.05, 0)


if __name__ == "__main__":
    unittest.main()
