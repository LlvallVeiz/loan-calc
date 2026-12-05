"""CSV / JSON export for schedules.

Money columns are emitted twice where useful: as integer cents
(exact, machine-friendly) in JSON, and as plain ``1234.56`` dollar
strings in CSV so spreadsheets parse them as numbers.
"""

from __future__ import annotations

import csv
import io
import json

from .amortization import AmortizationResult, ExtraPaymentResult, ScheduleRow
from .savings import SavingsResult

__all__ = [
    "amortization_to_csv",
    "amortization_to_json",
    "savings_to_csv",
    "savings_to_json",
    "schedule_rows_to_dicts",
]


def _dollars(cents: int) -> str:
    return f"{cents / 100:.2f}"


def schedule_rows_to_dicts(rows) -> list[dict]:
    """Amortization rows as JSON-ready dicts (integer cents)."""
    return [
        {
            "month": row.month,
            "payment_cents": row.payment_cents,
            "principal_cents": row.principal_cents,
            "interest_cents": row.interest_cents,
            "balance_cents": row.balance_cents,
        }
        for row in rows
    ]


def amortization_to_csv(result: AmortizationResult | ExtraPaymentResult) -> str:
    """Amortization schedule as CSV text (header + one row per month)."""
    rows = result.schedule
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["month", "payment", "principal", "interest", "balance"])
    for row in rows:
        writer.writerow(
            [
                row.month,
                _dollars(row.payment_cents),
                _dollars(row.principal_cents),
                _dollars(row.interest_cents),
                _dollars(row.balance_cents),
            ]
        )
    return buf.getvalue()


def amortization_to_json(result: AmortizationResult | ExtraPaymentResult) -> str:
    """Amortization result + schedule as JSON text."""
    if isinstance(result, ExtraPaymentResult):
        payload = {
            "type": "extra_payment",
            "principal_cents": result.baseline.principal_cents,
            "annual_rate": result.baseline.annual_rate,
            "months": result.baseline.months,
            "monthly_payment_cents": result.baseline.monthly_payment_cents,
            "extra_cents_per_month": result.extra_cents_per_month,
            "payoff_month": result.payoff_month,
            "total_interest_cents": result.total_interest_cents,
            "total_paid_cents": result.total_paid_cents,
            "interest_saved_cents": result.interest_saved_cents,
            "months_saved": result.months_saved,
            "schedule": schedule_rows_to_dicts(result.schedule),
        }
    else:
        payload = {
            "type": "amortization",
            "principal_cents": result.principal_cents,
            "annual_rate": result.annual_rate,
            "months": result.months,
            "monthly_payment_cents": result.monthly_payment_cents,
            "total_interest_cents": result.total_interest_cents,
            "total_paid_cents": result.total_paid_cents,
            "schedule": schedule_rows_to_dicts(result.schedule),
        }
    return json.dumps(payload, indent=2) + "\n"


def savings_to_csv(result: SavingsResult, yearly: bool = False) -> str:
    """Savings schedule as CSV; ``yearly=True`` keeps only year-end rows."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["month", "deposit", "interest", "balance"])
    for row in result.schedule:
        if yearly and row.month % 12 != 0 and row.month != result.months:
            continue
        writer.writerow(
            [
                row.month,
                _dollars(row.deposit_cents),
                _dollars(row.interest_cents),
                _dollars(row.balance_cents),
            ]
        )
    return buf.getvalue()


def savings_to_json(result: SavingsResult) -> str:
    """Savings result + schedule as JSON text."""
    payload = {
        "type": "savings",
        "initial_cents": result.initial_cents,
        "monthly_deposit_cents": result.monthly_deposit_cents,
        "annual_rate": result.annual_rate,
        "months": result.months,
        "future_value_cents": result.future_value_cents,
        "total_deposits_cents": result.total_deposits_cents,
        "total_interest_cents": result.total_interest_cents,
        "schedule": [
            {
                "month": row.month,
                "deposit_cents": row.deposit_cents,
                "interest_cents": row.interest_cents,
                "balance_cents": row.balance_cents,
            }
            for row in result.schedule
        ],
    }
    return json.dumps(payload, indent=2) + "\n"
