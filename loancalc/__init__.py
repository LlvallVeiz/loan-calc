"""loan-calc: loan amortization, payoff, savings and refinance math.

All money is integer cents; interest rounds half-even per period and
the final loan payment absorbs the residual so balances end at
exactly zero.  See ``loancalc.money`` for the rounding policy.
"""

from .amortization import (
    AmortizationResult,
    ExtraPaymentResult,
    ScheduleRow,
    amortization_schedule,
    extra_payment_analysis,
    monthly_payment_cents,
)
from .money import cents_to_dollars, dollars_to_cents, format_money
from .refinance import RefinanceResult, compare_refinance
from .savings import (
    SavingsResult,
    apr_to_ear,
    ear_to_apr,
    future_value_closed_form_cents,
    required_monthly_deposit_cents,
    savings_schedule,
)

__all__ = [
    "AmortizationResult",
    "ExtraPaymentResult",
    "RefinanceResult",
    "SavingsResult",
    "ScheduleRow",
    "amortization_schedule",
    "apr_to_ear",
    "cents_to_dollars",
    "compare_refinance",
    "dollars_to_cents",
    "ear_to_apr",
    "extra_payment_analysis",
    "format_money",
    "future_value_closed_form_cents",
    "monthly_payment_cents",
    "required_monthly_deposit_cents",
    "savings_schedule",
]

__version__ = "1.0.0"
