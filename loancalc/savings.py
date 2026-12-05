"""Savings growth: compound interest with regular monthly deposits.

Model (ordinary annuity, deposit at month-end):

Each month, in order:

1. interest = round_half_even(balance * r), ``r = annual_rate / 12``
2. balance += interest
3. balance += monthly_deposit

so a deposit starts earning interest the *following* month.  The
closed-form future value of the same stream (before per-period
rounding) is::

    FV = P * (1 + r)^n + D * ((1 + r)^n - 1) / r        (r > 0)
    FV = P + D * n                                       (r = 0)

where ``P`` is the starting balance, ``D`` the monthly deposit and
``n`` the number of months.  Per-period cent rounding can move the
simulated result a few cents away from the closed form; the
simulation is the authoritative output of this package.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .money import interest_cents, round_half_even_cents

__all__ = [
    "SavingsRow",
    "SavingsResult",
    "savings_schedule",
    "future_value_closed_form_cents",
    "required_monthly_deposit_cents",
    "apr_to_ear",
    "ear_to_apr",
    "validate_savings_inputs",
]


def validate_savings_inputs(
    initial_cents: int, monthly_deposit_cents: int, annual_rate: float, months: int
) -> None:
    if initial_cents < 0:
        raise ValueError("initial balance must not be negative")
    if monthly_deposit_cents < 0:
        raise ValueError("monthly deposit must not be negative")
    if annual_rate is None or annual_rate < 0 or annual_rate != annual_rate:
        raise ValueError("annual rate must not be negative")
    if not isinstance(months, int) or isinstance(months, bool) or months <= 0:
        raise ValueError("term in months must be positive (got <= 0)")


@dataclass(frozen=True)
class SavingsRow:
    month: int
    deposit_cents: int
    interest_cents: int
    balance_cents: int  # balance AFTER interest + deposit


@dataclass(frozen=True)
class SavingsResult:
    initial_cents: int
    monthly_deposit_cents: int
    annual_rate: float
    months: int
    schedule: tuple[SavingsRow, ...]
    future_value_cents: int
    total_deposits_cents: int
    total_interest_cents: int


def savings_schedule(
    initial_cents: int,
    monthly_deposit_cents: int,
    annual_rate: float,
    months: int,
) -> SavingsResult:
    """Simulate savings growth month by month (integer cents)."""
    validate_savings_inputs(initial_cents, monthly_deposit_cents, annual_rate, months)
    r = annual_rate / 12.0
    balance = initial_cents
    rows: list[SavingsRow] = []
    total_interest = 0
    for month in range(1, months + 1):
        interest = interest_cents(balance, r)
        balance += interest + monthly_deposit_cents
        total_interest += interest
        rows.append(
            SavingsRow(
                month=month,
                deposit_cents=monthly_deposit_cents,
                interest_cents=interest,
                balance_cents=balance,
            )
        )
    return SavingsResult(
        initial_cents=initial_cents,
        monthly_deposit_cents=monthly_deposit_cents,
        annual_rate=annual_rate,
        months=months,
        schedule=tuple(rows),
        future_value_cents=balance,
        total_deposits_cents=monthly_deposit_cents * months,
        total_interest_cents=total_interest,
    )


def future_value_closed_form_cents(
    initial_cents: int,
    monthly_deposit_cents: int,
    annual_rate: float,
    months: int,
) -> int:
    """Closed-form FV (rounded half-even once at the end, no per-period rounding)."""
    validate_savings_inputs(initial_cents, monthly_deposit_cents, annual_rate, months)
    r = annual_rate / 12.0
    if r == 0:
        return initial_cents + monthly_deposit_cents * months
    factor = (1.0 + r) ** months
    fv = initial_cents * factor + monthly_deposit_cents * (factor - 1.0) / r
    return round_half_even_cents(fv)


def required_monthly_deposit_cents(
    target_fv_cents: int,
    initial_cents: int,
    annual_rate: float,
    months: int,
) -> int:
    """Smallest monthly deposit (cents) whose simulation reaches ``target_fv_cents``.

    Starts from the closed-form annuity solution
    ``D = (FV - P(1+r)^n) * r / ((1+r)^n - 1)`` (``D = (FV - P)/n``
    when ``r = 0``), then adjusts by single cents against the actual
    per-period-rounded simulation so the returned deposit is exact
    under this package's rounding policy.  Returns 0 if the initial
    balance alone already reaches the target.
    """
    if target_fv_cents < 0:
        raise ValueError("target future value must not be negative")
    validate_savings_inputs(initial_cents, 0, annual_rate, months)
    r = annual_rate / 12.0
    if r == 0:
        needed = math.ceil((target_fv_cents - initial_cents) / months)
    else:
        factor = (1.0 + r) ** months
        needed = math.ceil(
            (target_fv_cents - initial_cents * factor) * r / (factor - 1.0)
        )
    deposit = max(0, int(needed))
    # Correct for per-period rounding: walk to the exact minimum.
    while deposit > 0 and (
        savings_schedule(initial_cents, deposit - 1, annual_rate, months)
        .future_value_cents
        >= target_fv_cents
    ):
        deposit -= 1
    while (
        savings_schedule(initial_cents, deposit, annual_rate, months)
        .future_value_cents
        < target_fv_cents
    ):
        deposit += 1
    return deposit


def apr_to_ear(apr: float, compounds_per_year: int = 12) -> float:
    """Effective annual rate from a nominal APR: ``EAR = (1 + APR/m)^m - 1``."""
    if apr < 0 or apr != apr:
        raise ValueError("APR must not be negative")
    if not isinstance(compounds_per_year, int) or compounds_per_year <= 0:
        raise ValueError("compounds per year must be a positive integer")
    return (1.0 + apr / compounds_per_year) ** compounds_per_year - 1.0


def ear_to_apr(ear: float, compounds_per_year: int = 12) -> float:
    """Nominal APR from an effective annual rate: ``APR = m*((1+EAR)^(1/m) - 1)``."""
    if ear < 0 or ear != ear:
        raise ValueError("EAR must not be negative")
    if not isinstance(compounds_per_year, int) or compounds_per_year <= 0:
        raise ValueError("compounds per year must be a positive integer")
    return compounds_per_year * ((1.0 + ear) ** (1.0 / compounds_per_year) - 1.0)
