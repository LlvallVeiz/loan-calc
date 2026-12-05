"""Amortization + extra-payment tests with hand-verifiable values."""

import unittest

from loancalc.amortization import (
    amortization_schedule,
    extra_payment_analysis,
    monthly_payment_cents,
)
from loancalc.money import dollars_to_cents


class TestMonthlyPayment(unittest.TestCase):
    def test_known_payment_100k_6pct_360(self):
        # Classic textbook value: $100,000 at 6%/yr for 30 years
        # costs $599.55/month.
        pmt = monthly_payment_cents(dollars_to_cents(100_000), 0.06, 360)
        self.assertEqual(pmt, 59_955)

    def test_zero_rate_payment_is_principal_over_n(self):
        # $1,200 over 12 months at 0% -> exactly $100.00/month.
        self.assertEqual(monthly_payment_cents(120_000, 0.0, 12), 10_000)

    def test_zero_rate_uneven_division_rounds_half_even(self):
        # 10000 cents / 3 = 3333.33... -> 3333 regular payment.
        self.assertEqual(monthly_payment_cents(10_000, 0.0, 3), 3_333)


class TestSchedule(unittest.TestCase):
    def test_principal_sums_and_final_balance_zero(self):
        result = amortization_schedule(dollars_to_cents(100_000), 0.06, 360)
        self.assertEqual(len(result.schedule), 360)
        self.assertEqual(
            sum(row.principal_cents for row in result.schedule), 10_000_000
        )
        self.assertEqual(result.schedule[-1].balance_cents, 0)

    def test_totals_consistent(self):
        result = amortization_schedule(dollars_to_cents(50_000), 0.045, 180)
        self.assertEqual(
            result.total_interest_cents,
            sum(row.interest_cents for row in result.schedule),
        )
        self.assertEqual(
            result.total_paid_cents,
            sum(row.payment_cents for row in result.schedule),
        )
        self.assertEqual(
            result.total_paid_cents,
            result.principal_cents + result.total_interest_cents,
        )
        for row in result.schedule:
            self.assertEqual(
                row.payment_cents, row.principal_cents + row.interest_cents
            )

    def test_first_month_interest_hand_checked(self):
        # $100,000 at 6%/yr: first month interest = 100000 * 0.005 = $500.00.
        result = amortization_schedule(10_000_000, 0.06, 360)
        first = result.schedule[0]
        self.assertEqual(first.interest_cents, 50_000)
        self.assertEqual(first.principal_cents, 59_955 - 50_000)
        self.assertEqual(first.balance_cents, 10_000_000 - 9_955)

    def test_zero_rate_schedule(self):
        result = amortization_schedule(120_000, 0.0, 12)
        self.assertEqual(result.total_interest_cents, 0)
        self.assertTrue(all(row.interest_cents == 0 for row in result.schedule))
        self.assertTrue(all(row.payment_cents == 10_000 for row in result.schedule))
        self.assertEqual(result.schedule[-1].balance_cents, 0)

    def test_zero_rate_final_payment_absorbs_residual(self):
        # $100.00 over 3 months at 0%: 33.33, 33.33, 33.34.
        result = amortization_schedule(10_000, 0.0, 3)
        payments = [row.payment_cents for row in result.schedule]
        self.assertEqual(payments, [3_333, 3_333, 3_334])
        self.assertEqual(result.schedule[-1].balance_cents, 0)

    def test_balances_strictly_decrease(self):
        result = amortization_schedule(dollars_to_cents(25_000), 0.07, 120)
        balances = [row.balance_cents for row in result.schedule]
        self.assertTrue(all(b2 < b1 for b1, b2 in zip(balances, balances[1:])))


class TestExtraPayment(unittest.TestCase):
    def test_zero_rate_exact_payoff_month(self):
        # Hand-checkable: $1,200 at 0%, regular $100/mo + $100 extra
        # = $200/mo -> paid off in exactly 6 months, saving 6 months.
        result = extra_payment_analysis(120_000, 0.0, 12, 10_000)
        self.assertEqual(result.payoff_month, 6)
        self.assertEqual(result.months_saved, 6)
        self.assertEqual(result.total_interest_cents, 0)
        self.assertEqual(result.interest_saved_cents, 0)
        self.assertEqual(
            sum(row.principal_cents for row in result.schedule), 120_000
        )
        self.assertEqual(result.schedule[-1].balance_cents, 0)

    def test_extra_payment_shortens_and_saves_interest(self):
        result = extra_payment_analysis(
            dollars_to_cents(100_000), 0.06, 360, dollars_to_cents(200)
        )
        self.assertLess(result.payoff_month, 360)
        self.assertGreater(result.months_saved, 0)
        self.assertGreater(result.interest_saved_cents, 0)
        self.assertEqual(
            result.interest_saved_cents,
            result.baseline.total_interest_cents - result.total_interest_cents,
        )
        self.assertEqual(
            sum(row.principal_cents for row in result.schedule), 10_000_000
        )
        self.assertEqual(result.schedule[-1].balance_cents, 0)

    def test_zero_extra_matches_baseline(self):
        result = extra_payment_analysis(500_000, 0.05, 60, 0)
        self.assertEqual(result.payoff_month, 60)
        self.assertEqual(result.months_saved, 0)
        self.assertEqual(result.interest_saved_cents, 0)
        self.assertEqual(result.schedule, result.baseline.schedule)

    def test_negative_extra_rejected(self):
        with self.assertRaises(ValueError):
            extra_payment_analysis(120_000, 0.0, 12, -1)


class TestValidation(unittest.TestCase):
    def test_negative_principal_rejected(self):
        with self.assertRaisesRegex(ValueError, "principal"):
            monthly_payment_cents(-100, 0.06, 360)

    def test_zero_principal_rejected(self):
        with self.assertRaisesRegex(ValueError, "principal"):
            amortization_schedule(0, 0.06, 360)

    def test_negative_rate_rejected(self):
        with self.assertRaisesRegex(ValueError, "rate"):
            monthly_payment_cents(100_000, -0.01, 360)

    def test_zero_term_rejected(self):
        with self.assertRaisesRegex(ValueError, "months"):
            monthly_payment_cents(100_000, 0.06, 0)

    def test_negative_term_rejected(self):
        with self.assertRaisesRegex(ValueError, "months"):
            amortization_schedule(100_000, 0.06, -12)


if __name__ == "__main__":
    unittest.main()
