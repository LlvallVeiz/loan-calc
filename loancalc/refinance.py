"""Refinance comparison: keep the old loan vs. take a new one.

Inputs: the old loan's *remaining* balance, rate and remaining
months; the new loan's rate and term; and closing costs, either paid
upfront in cash or financed (added to the new principal).

Outputs: both monthly payments, the monthly payment saving,
the break-even month, and total-interest figures.

Comparison-horizon assumption (stated explicitly because it decides
the answer): the headline interest comparison is over each loan's
**full remaining term** — old loan to its payoff vs. new loan to its
payoff.  Because the terms may differ, the result also reports a
**common-horizon** comparison at ``min(old_months, new_months)``:
payments made up to the horizon plus the balance still owed at the
horizon (a dollar owed at the horizon is a dollar of cost), which is
the fair like-for-like figure when terms differ.

Break-even month: the first month where cumulative monthly payment
savings cover the *upfront* closing costs.  If closing costs are
financed there is no upfront outlay, so break-even is month 1
whenever the new payment is lower (the financed costs still show up
in the new loan's principal and total interest).  If the new payment
is not lower, break-even is ``None`` ("never" on payment savings
alone).  Break-even on payment savings ignores balance differences;
the common-horizon net benefit is the stricter measure.
"""

from __future__ import annotations

from dataclasses import dataclass

from .amortization import amortization_schedule, monthly_payment_cents

__all__ = ["RefinanceResult", "compare_refinance"]


@dataclass(frozen=True)
class RefinanceResult:
    balance_cents: int
    old_annual_rate: float
    old_remaining_months: int
    new_annual_rate: float
    new_term_months: int
    closing_costs_cents: int
    costs_financed: bool
    old_payment_cents: int
    new_payment_cents: int
    new_principal_cents: int
    monthly_savings_cents: int  # old - new; negative means new costs more/mo
    break_even_month: int | None  # None = never (on payment savings alone)
    old_total_interest_cents: int
    new_total_interest_cents: int
    interest_saved_full_term_cents: int  # old - new over full terms
    horizon_months: int
    horizon_net_benefit_cents: int  # >0 means refinancing wins at the horizon


def _cost_to_horizon(schedule, horizon: int) -> int:
    """Payments made through ``horizon`` + balance still owed then."""
    paid = sum(row.payment_cents for row in schedule if row.month <= horizon)
    owed = 0
    for row in schedule:
        if row.month == horizon:
            owed = row.balance_cents
            break
    else:
        owed = schedule[-1].balance_cents if schedule else 0
    return paid + owed


def compare_refinance(
    balance_cents: int,
    old_annual_rate: float,
    old_remaining_months: int,
    new_annual_rate: float,
    new_term_months: int,
    closing_costs_cents: int = 0,
    costs_financed: bool = False,
) -> RefinanceResult:
    """Compare keeping the old loan against refinancing into the new one."""
    if closing_costs_cents < 0:
        raise ValueError("closing costs must not be negative")
    # monthly_payment_cents validates balance/rate/term for both loans.
    old_payment = monthly_payment_cents(
        balance_cents, old_annual_rate, old_remaining_months
    )
    new_principal = balance_cents + (closing_costs_cents if costs_financed else 0)
    new_payment = monthly_payment_cents(
        new_principal, new_annual_rate, new_term_months
    )

    old_sched = amortization_schedule(
        balance_cents, old_annual_rate, old_remaining_months
    )
    new_sched = amortization_schedule(new_principal, new_annual_rate, new_term_months)

    monthly_savings = old_payment - new_payment
    upfront = 0 if costs_financed else closing_costs_cents
    if monthly_savings <= 0:
        break_even: int | None = None
    elif upfront == 0:
        break_even = 1
    else:
        # First month m with m * monthly_savings >= upfront.
        break_even = -(-upfront // monthly_savings)  # ceil division
        if break_even > new_term_months and break_even > old_remaining_months:
            # Savings stop being comparable once the old loan would
            # have ended; still report the arithmetic month but only
            # if it lands within the new loan's life.
            if break_even > new_term_months:
                break_even = None

    horizon = min(old_remaining_months, new_term_months)
    old_cost = _cost_to_horizon(old_sched.schedule, horizon)
    new_cost = _cost_to_horizon(new_sched.schedule, horizon) + upfront
    horizon_net_benefit = old_cost - new_cost

    return RefinanceResult(
        balance_cents=balance_cents,
        old_annual_rate=old_annual_rate,
        old_remaining_months=old_remaining_months,
        new_annual_rate=new_annual_rate,
        new_term_months=new_term_months,
        closing_costs_cents=closing_costs_cents,
        costs_financed=costs_financed,
        old_payment_cents=old_payment,
        new_payment_cents=new_payment,
        new_principal_cents=new_principal,
        monthly_savings_cents=monthly_savings,
        break_even_month=break_even,
        old_total_interest_cents=old_sched.total_interest_cents,
        new_total_interest_cents=new_sched.total_interest_cents,
        interest_saved_full_term_cents=(
            old_sched.total_interest_cents - new_sched.total_interest_cents
        ),
        horizon_months=horizon,
        horizon_net_benefit_cents=horizon_net_benefit,
    )
