"""Loan amortization: monthly payment, schedules, extra payments.

Formulas
--------
Monthly rate ``r = annual_rate / 12`` (``annual_rate`` is a fraction,
e.g. ``0.06`` for 6%/yr).  For principal ``P`` (cents) over ``n``
monthly payments, the level payment is the standard annuity formula::

    PMT = P * r * (1 + r)^n / ((1 + r)^n - 1)        (r > 0)
    PMT = P / n                                       (r = 0)

Each month::

    interest  = round_half_even(balance * r)
    principal = payment - interest
    balance  -= principal

The final payment is adjusted to ``balance + interest`` so the loan
ends at exactly zero and principal components sum to ``P`` exactly
(see :mod:`loancalc.money` for the rounding policy).
"""

from __future__ import annotations

from dataclasses import dataclass

from .money import interest_cents, round_half_even_cents

__all__ = [
    "ScheduleRow",
    "AmortizationResult",
    "ExtraPaymentResult",
    "monthly_payment_cents",
    "amortization_schedule",
    "extra_payment_analysis",
    "validate_loan_inputs",
]


def validate_loan_inputs(
    principal_cents: int, annual_rate: float, months: int
) -> None:
    """Raise ``ValueError`` with a clear message for invalid loan inputs."""
    if not isinstance(principal_cents, int) or isinstance(principal_cents, bool):
        raise ValueError("principal must be an integer number of cents")
    if principal_cents <= 0:
        raise ValueError("principal must be positive (got <= 0 cents)")
    if annual_rate is None or annual_rate < 0:
        raise ValueError("annual rate must not be negative")
    if annual_rate != annual_rate:  # NaN guard
        raise ValueError("annual rate must be a real number")
    if not isinstance(months, int) or isinstance(months, bool):
        raise ValueError("term in months must be an integer")
    if months <= 0:
        raise ValueError("term in months must be positive (got <= 0)")


@dataclass(frozen=True)
class ScheduleRow:
    """One month of an amortization schedule (all amounts in cents)."""

    month: int
    payment_cents: int
    principal_cents: int
    interest_cents: int
    balance_cents: int  # balance AFTER this month's payment


@dataclass(frozen=True)
class AmortizationResult:
    principal_cents: int
    annual_rate: float
    months: int
    monthly_payment_cents: int
    schedule: tuple[ScheduleRow, ...]
    total_interest_cents: int
    total_paid_cents: int


@dataclass(frozen=True)
class ExtraPaymentResult:
    baseline: AmortizationResult
    extra_cents_per_month: int
    payoff_month: int
    schedule: tuple[ScheduleRow, ...]
    total_interest_cents: int
    total_paid_cents: int
    interest_saved_cents: int
    months_saved: int


def monthly_payment_cents(
    principal_cents: int, annual_rate: float, months: int
) -> int:
    """Level monthly payment in cents, rounded half-even.

    Known check: $100,000 at 6%/yr over 360 months -> 59955 cents
    ($599.55).
    """
    validate_loan_inputs(principal_cents, annual_rate, months)
    r = annual_rate / 12.0
    if r == 0:
        return round_half_even_cents(principal_cents / months)
    factor = (1.0 + r) ** months
    pmt = principal_cents * r * factor / (factor - 1.0)
    return round_half_even_cents(pmt)


def amortization_schedule(
    principal_cents: int, annual_rate: float, months: int
) -> AmortizationResult:
    """Build the full month-by-month amortization schedule.

    The regular payment is :func:`monthly_payment_cents`; the final
    month's payment is adjusted so the ending balance is exactly 0.
    A safety guard also ends the schedule early if rounding makes the
    balance reach zero before the nominal final month (can only
    happen for tiny loans where the rounded payment overpays).
    """
    payment = monthly_payment_cents(principal_cents, annual_rate, months)
    r = annual_rate / 12.0
    balance = principal_cents
    rows: list[ScheduleRow] = []
    total_interest = 0

    for month in range(1, months + 1):
        interest = interest_cents(balance, r)
        if month == months or payment - interest >= balance:
            # Final payment: clear the remaining balance exactly.
            principal_part = balance
            actual_payment = balance + interest
            balance = 0
        else:
            principal_part = payment - interest
            if principal_part <= 0:
                raise ValueError(
                    "monthly payment does not cover monthly interest; "
                    "the loan would never amortize (negative amortization)"
                )
            actual_payment = payment
            balance -= principal_part
        total_interest += interest
        rows.append(
            ScheduleRow(
                month=month,
                payment_cents=actual_payment,
                principal_cents=principal_part,
                interest_cents=interest,
                balance_cents=balance,
            )
        )
        if balance == 0:
            break

    total_paid = principal_cents + total_interest
    return AmortizationResult(
        principal_cents=principal_cents,
        annual_rate=annual_rate,
        months=months,
        monthly_payment_cents=payment,
        schedule=tuple(rows),
        total_interest_cents=total_interest,
        total_paid_cents=total_paid,
    )


def extra_payment_analysis(
    principal_cents: int,
    annual_rate: float,
    months: int,
    extra_cents_per_month: int,
) -> ExtraPaymentResult:
    """Analyse paying ``extra_cents_per_month`` of extra principal monthly.

    The extra amount is applied to principal every month on top of
    the regular payment (capped in the final month so the balance
    lands exactly on zero).  Returns the payoff month, totals, and
    savings versus the no-extra baseline.
    """
    validate_loan_inputs(principal_cents, annual_rate, months)
    if extra_cents_per_month < 0:
        raise ValueError("extra payment must not be negative")

    baseline = amortization_schedule(principal_cents, annual_rate, months)
    if extra_cents_per_month == 0:
        return ExtraPaymentResult(
            baseline=baseline,
            extra_cents_per_month=0,
            payoff_month=baseline.schedule[-1].month,
            schedule=baseline.schedule,
            total_interest_cents=baseline.total_interest_cents,
            total_paid_cents=baseline.total_paid_cents,
            interest_saved_cents=0,
            months_saved=0,
        )

    r = annual_rate / 12.0
    regular = baseline.monthly_payment_cents
    balance = principal_cents
    rows: list[ScheduleRow] = []
    total_interest = 0
    month = 0
    # Hard cap: with a positive extra the loan must end no later than
    # the baseline term; the cap only guards against logic errors.
    while balance > 0:
        month += 1
        if month > months + 1:  # pragma: no cover - defensive
            raise RuntimeError("extra-payment schedule did not terminate")
        interest = interest_cents(balance, r)
        due_principal = balance
        wanted_principal = (regular - interest) + extra_cents_per_month
        if wanted_principal >= due_principal or month == months:
            principal_part = due_principal
            actual_payment = due_principal + interest
            balance = 0
        else:
            principal_part = wanted_principal
            if principal_part <= 0:
                raise ValueError(
                    "monthly payment does not cover monthly interest; "
                    "the loan would never amortize (negative amortization)"
                )
            actual_payment = regular + extra_cents_per_month
            balance -= principal_part
        total_interest += interest
        rows.append(
            ScheduleRow(
                month=month,
                payment_cents=actual_payment,
                principal_cents=principal_part,
                interest_cents=interest,
                balance_cents=balance,
            )
        )

    payoff_month = rows[-1].month
    return ExtraPaymentResult(
        baseline=baseline,
        extra_cents_per_month=extra_cents_per_month,
        payoff_month=payoff_month,
        schedule=tuple(rows),
        total_interest_cents=total_interest,
        total_paid_cents=principal_cents + total_interest,
        interest_saved_cents=baseline.total_interest_cents - total_interest,
        months_saved=baseline.schedule[-1].month - payoff_month,
    )
