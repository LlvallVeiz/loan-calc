"""Refinance comparison tests, incl. a hand-computable break-even case."""

import unittest

from loancalc.money import dollars_to_cents
from loancalc.refinance import compare_refinance


class TestBreakEvenHandCase(unittest.TestCase):
    def test_zero_rate_hand_computable(self):
        # Old: $1,200 at 0%, 12 months left -> $100/mo.
        # New: $1,200 at 0%, 24 months -> $50/mo. Savings $50/mo.
        # Closing costs $120 upfront -> cumulative savings reach
        # $150 at month 3, so break-even = month 3.
        result = compare_refinance(
            balance_cents=120_000,
            old_annual_rate=0.0,
            old_remaining_months=12,
            new_annual_rate=0.0,
            new_term_months=24,
            closing_costs_cents=12_000,
            costs_financed=False,
        )
        self.assertEqual(result.old_payment_cents, 10_000)
        self.assertEqual(result.new_payment_cents, 5_000)
        self.assertEqual(result.monthly_savings_cents, 5_000)
        self.assertEqual(result.break_even_month, 3)
        self.assertEqual(result.old_total_interest_cents, 0)
        self.assertEqual(result.new_total_interest_cents, 0)
        # Common horizon = 12 months: old cost $1,200 (paid off);
        # new cost = $600 paid + $600 still owed + $120 upfront = $1,320,
        # so refinancing is $120 worse at the horizon (the closing costs).
        self.assertEqual(result.horizon_months, 12)
        self.assertEqual(result.horizon_net_benefit_cents, -12_000)

    def test_financed_costs_break_even_immediately_when_payment_lower(self):
        result = compare_refinance(
            balance_cents=120_000,
            old_annual_rate=0.0,
            old_remaining_months=12,
            new_annual_rate=0.0,
            new_term_months=24,
            closing_costs_cents=12_000,
            costs_financed=True,
        )
        # New principal $1,320 over 24 months -> $55/mo, still < $100.
        self.assertEqual(result.new_principal_cents, 132_000)
        self.assertEqual(result.new_payment_cents, 5_500)
        self.assertEqual(result.break_even_month, 1)

    def test_no_savings_means_never_breaks_even(self):
        # Same rate/term but with closing costs: payment identical.
        result = compare_refinance(
            balance_cents=120_000,
            old_annual_rate=0.0,
            old_remaining_months=12,
            new_annual_rate=0.0,
            new_term_months=12,
            closing_costs_cents=12_000,
        )
        self.assertEqual(result.monthly_savings_cents, 0)
        self.assertIsNone(result.break_even_month)


class TestRefinanceWithInterest(unittest.TestCase):
    def test_lower_rate_saves_interest(self):
        result = compare_refinance(
            balance_cents=dollars_to_cents(80_000),
            old_annual_rate=0.07,
            old_remaining_months=240,
            new_annual_rate=0.055,
            new_term_months=240,
            closing_costs_cents=dollars_to_cents(3_000),
        )
        self.assertGreater(result.monthly_savings_cents, 0)
        self.assertGreater(result.interest_saved_full_term_cents, 0)
        self.assertIsNotNone(result.break_even_month)
        # Break-even arithmetic: first month m with m*savings >= $3,000.
        m = result.break_even_month
        self.assertGreaterEqual(m * result.monthly_savings_cents, 300_000)
        self.assertLess((m - 1) * result.monthly_savings_cents, 300_000)
        # Same term both sides, lower rate: horizon benefit positive.
        self.assertGreater(result.horizon_net_benefit_cents, 0)

    def test_extending_term_can_raise_total_interest(self):
        # Dropping the rate but stretching 10y -> 30y can cost more
        # interest overall even though the payment falls.
        result = compare_refinance(
            balance_cents=dollars_to_cents(80_000),
            old_annual_rate=0.06,
            old_remaining_months=120,
            new_annual_rate=0.05,
            new_term_months=360,
            closing_costs_cents=0,
        )
        self.assertGreater(result.monthly_savings_cents, 0)
        self.assertLess(result.interest_saved_full_term_cents, 0)

    def test_negative_closing_costs_rejected(self):
        with self.assertRaises(ValueError):
            compare_refinance(120_000, 0.05, 120, 0.04, 120, closing_costs_cents=-1)

    def test_invalid_old_loan_rejected(self):
        with self.assertRaises(ValueError):
            compare_refinance(-120_000, 0.05, 120, 0.04, 120)
        with self.assertRaises(ValueError):
            compare_refinance(120_000, -0.05, 120, 0.04, 120)
        with self.assertRaises(ValueError):
            compare_refinance(120_000, 0.05, 0, 0.04, 120)


if __name__ == "__main__":
    unittest.main()
