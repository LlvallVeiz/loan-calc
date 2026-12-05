"""Money helpers: integer-cents arithmetic with round-half-even.

All monetary amounts inside this package are stored as integer cents
(e.g. $599.55 is ``59955``).  Floating-point dollars are only used at
the CLI boundary and are converted immediately with :func:`dollars_to_cents`.

Rounding policy (applies everywhere in the package):

* Interest for one period is ``round_half_even(balance_cents * r)``
  where ``r`` is the periodic (monthly) rate.  Round-half-even
  ("banker's rounding") means a value exactly halfway between two
  cents rounds to the even cent, which avoids the systematic upward
  bias of round-half-up over many periods.
* The regular monthly payment is the closed-form annuity payment
  rounded half-even to the nearest cent.
* The *final* payment of an amortization schedule is adjusted by the
  residual cents so the ending balance is exactly ``0`` and the sum
  of principal components equals the original principal exactly.
  Concretely, in the last period the payment becomes
  ``balance + interest`` instead of the regular payment.
"""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal

__all__ = [
    "round_half_even_cents",
    "dollars_to_cents",
    "cents_to_dollars",
    "format_money",
    "interest_cents",
]


def round_half_even_cents(value: float | Decimal | int) -> int:
    """Round a (possibly fractional) cent amount to integer cents.

    Uses ``Decimal`` with ``ROUND_HALF_EVEN`` so ties go to the even
    cent.  Floats are converted through ``str`` to avoid binary
    floating-point noise such as ``2.675 -> 2.67499999...``.
    """
    dec = value if isinstance(value, Decimal) else Decimal(str(value))
    return int(dec.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))


def dollars_to_cents(dollars: float | int | str | Decimal) -> int:
    """Convert a dollar amount to integer cents, rounding half-even."""
    dec = dollars if isinstance(dollars, Decimal) else Decimal(str(dollars))
    return int((dec * 100).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))


def cents_to_dollars(cents: int) -> float:
    """Convert integer cents to a float dollar amount (display only)."""
    return cents / 100.0


def format_money(cents: int) -> str:
    """Format integer cents as ``$1,234.56`` (negative: ``-$1,234.56``)."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(int(cents)), 100)
    return f"{sign}${whole:,}.{frac:02d}"


def interest_cents(balance_cents: int, periodic_rate: float) -> int:
    """Interest accrued on ``balance_cents`` for one period, in cents.

    ``interest = round_half_even(balance_cents * periodic_rate)``

    The multiplication is done in ``Decimal`` (rate via ``str``) so the
    half-even tie behaviour is exact for the decimal rate the caller
    supplied.
    """
    if balance_cents == 0 or periodic_rate == 0:
        return 0
    product = Decimal(int(balance_cents)) * Decimal(str(periodic_rate))
    return int(product.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))
