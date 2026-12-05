"""Command-line interface (argparse subcommands).

Usage::

    python3 main.py amortize --principal 100000 --rate 6 --months 360
    python3 main.py payoff   --principal 100000 --rate 6 --months 360 --extra 200
    python3 main.py savings  --initial 1000 --deposit 200 --rate 5 --months 120
    python3 main.py savings  --target 50000 --rate 5 --months 120   (solve deposit)
    python3 main.py compare  --balance 80000 --old-rate 7 --old-months 240 \
                             --new-rate 5.5 --new-months 240 --closing-costs 3000
    python3 main.py rate     --apr 12 --compounds 12

Rates on the CLI are percentages (``6`` means 6%/yr); amounts are
dollars.  ``--format table|csv|json`` selects the output shape and
``--output FILE`` writes it to a file instead of stdout.
"""

from __future__ import annotations

import argparse
import json
import sys

from .amortization import amortization_schedule, extra_payment_analysis
from .export import (
    amortization_to_csv,
    amortization_to_json,
    savings_to_csv,
    savings_to_json,
)
from .money import dollars_to_cents, format_money
from .refinance import compare_refinance
from .savings import (
    apr_to_ear,
    ear_to_apr,
    required_monthly_deposit_cents,
    savings_schedule,
)

__all__ = ["build_parser", "main"]


def _add_format_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--format",
        choices=["table", "csv", "json"],
        default="table",
        help="output format (default: table)",
    )
    parser.add_argument(
        "--output",
        metavar="FILE",
        default=None,
        help="write output to FILE instead of stdout",
    )


def _emit(text: str, output: str | None) -> None:
    if output:
        with open(output, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        print(f"wrote {output}")
    else:
        sys.stdout.write(text)


def _amortize_table(result) -> str:
    lines = [
        f"Principal: {format_money(result.principal_cents)}   "
        f"Rate: {result.annual_rate * 100:.4g}%/yr   Term: {result.months} months",
        f"Monthly payment: {format_money(result.monthly_payment_cents)}",
        f"Total interest:  {format_money(result.total_interest_cents)}",
        f"Total paid:      {format_money(result.total_paid_cents)}",
        "",
        f"{'Month':>6} {'Payment':>12} {'Principal':>12} {'Interest':>12} {'Balance':>14}",
    ]
    for row in result.schedule:
        lines.append(
            f"{row.month:>6} {format_money(row.payment_cents):>12} "
            f"{format_money(row.principal_cents):>12} "
            f"{format_money(row.interest_cents):>12} "
            f"{format_money(row.balance_cents):>14}"
        )
    return "\n".join(lines) + "\n"


def _payoff_table(result) -> str:
    base = result.baseline
    lines = [
        f"Principal: {format_money(base.principal_cents)}   "
        f"Rate: {base.annual_rate * 100:.4g}%/yr   Term: {base.months} months",
        f"Regular payment: {format_money(base.monthly_payment_cents)}   "
        f"Extra principal: {format_money(result.extra_cents_per_month)}/month",
        f"Baseline:  payoff month {base.schedule[-1].month}, "
        f"total interest {format_money(base.total_interest_cents)}",
        f"With extra: payoff month {result.payoff_month}, "
        f"total interest {format_money(result.total_interest_cents)}",
        f"Interest saved: {format_money(result.interest_saved_cents)}   "
        f"Months saved: {result.months_saved}",
        "",
        f"{'Month':>6} {'Payment':>12} {'Principal':>12} {'Interest':>12} {'Balance':>14}",
    ]
    for row in result.schedule:
        lines.append(
            f"{row.month:>6} {format_money(row.payment_cents):>12} "
            f"{format_money(row.principal_cents):>12} "
            f"{format_money(row.interest_cents):>12} "
            f"{format_money(row.balance_cents):>14}"
        )
    return "\n".join(lines) + "\n"


def _savings_table(result, yearly: bool) -> str:
    lines = [
        f"Initial: {format_money(result.initial_cents)}   "
        f"Deposit: {format_money(result.monthly_deposit_cents)}/month   "
        f"Rate: {result.annual_rate * 100:.4g}%/yr   Term: {result.months} months",
        f"Future value:    {format_money(result.future_value_cents)}",
        f"Total deposits:  {format_money(result.total_deposits_cents)}",
        f"Total interest:  {format_money(result.total_interest_cents)}",
        "",
        f"{'Month':>6} {'Deposit':>12} {'Interest':>12} {'Balance':>14}",
    ]
    for row in result.schedule:
        if yearly and row.month % 12 != 0 and row.month != result.months:
            continue
        lines.append(
            f"{row.month:>6} {format_money(row.deposit_cents):>12} "
            f"{format_money(row.interest_cents):>12} "
            f"{format_money(row.balance_cents):>14}"
        )
    return "\n".join(lines) + "\n"


def _compare_table(result) -> str:
    break_even = (
        f"month {result.break_even_month}"
        if result.break_even_month is not None
        else "never (new payment is not lower, or savings never cover costs)"
    )
    financed_note = "financed into the new loan" if result.costs_financed else "paid upfront"
    lines = [
        f"Remaining balance: {format_money(result.balance_cents)}",
        f"Old loan: {result.old_annual_rate * 100:.4g}%/yr, "
        f"{result.old_remaining_months} months left, "
        f"payment {format_money(result.old_payment_cents)}, "
        f"remaining interest {format_money(result.old_total_interest_cents)}",
        f"New loan: {result.new_annual_rate * 100:.4g}%/yr, "
        f"{result.new_term_months} months, "
        f"principal {format_money(result.new_principal_cents)}, "
        f"payment {format_money(result.new_payment_cents)}, "
        f"total interest {format_money(result.new_total_interest_cents)}",
        f"Closing costs: {format_money(result.closing_costs_cents)} ({financed_note})",
        f"Monthly savings: {format_money(result.monthly_savings_cents)}",
        f"Break-even: {break_even}",
        f"Interest saved over full terms: "
        f"{format_money(result.interest_saved_full_term_cents)}",
        f"Net benefit at common horizon ({result.horizon_months} months, "
        f"payments + balance owed): {format_money(result.horizon_net_benefit_cents)}",
    ]
    return "\n".join(lines) + "\n"


def _compare_json(result) -> str:
    payload = {
        "type": "refinance_comparison",
        "balance_cents": result.balance_cents,
        "old_annual_rate": result.old_annual_rate,
        "old_remaining_months": result.old_remaining_months,
        "new_annual_rate": result.new_annual_rate,
        "new_term_months": result.new_term_months,
        "closing_costs_cents": result.closing_costs_cents,
        "costs_financed": result.costs_financed,
        "old_payment_cents": result.old_payment_cents,
        "new_payment_cents": result.new_payment_cents,
        "new_principal_cents": result.new_principal_cents,
        "monthly_savings_cents": result.monthly_savings_cents,
        "break_even_month": result.break_even_month,
        "old_total_interest_cents": result.old_total_interest_cents,
        "new_total_interest_cents": result.new_total_interest_cents,
        "interest_saved_full_term_cents": result.interest_saved_full_term_cents,
        "horizon_months": result.horizon_months,
        "horizon_net_benefit_cents": result.horizon_net_benefit_cents,
    }
    return json.dumps(payload, indent=2) + "\n"


def _cmd_amortize(args) -> int:
    result = amortization_schedule(
        dollars_to_cents(args.principal), args.rate / 100.0, args.months
    )
    if args.format == "csv":
        _emit(amortization_to_csv(result), args.output)
    elif args.format == "json":
        _emit(amortization_to_json(result), args.output)
    else:
        _emit(_amortize_table(result), args.output)
    return 0


def _cmd_payoff(args) -> int:
    result = extra_payment_analysis(
        dollars_to_cents(args.principal),
        args.rate / 100.0,
        args.months,
        dollars_to_cents(args.extra),
    )
    if args.format == "csv":
        _emit(amortization_to_csv(result), args.output)
    elif args.format == "json":
        _emit(amortization_to_json(result), args.output)
    else:
        _emit(_payoff_table(result), args.output)
    return 0


def _cmd_savings(args) -> int:
    initial = dollars_to_cents(args.initial)
    if args.target is not None:
        deposit = required_monthly_deposit_cents(
            dollars_to_cents(args.target), initial, args.rate / 100.0, args.months
        )
        print(
            f"Required monthly deposit to reach {format_money(dollars_to_cents(args.target))} "
            f"in {args.months} months: {format_money(deposit)}"
        )
    else:
        deposit = dollars_to_cents(args.deposit)
    result = savings_schedule(initial, deposit, args.rate / 100.0, args.months)
    if args.format == "csv":
        _emit(savings_to_csv(result, yearly=args.yearly), args.output)
    elif args.format == "json":
        _emit(savings_to_json(result), args.output)
    else:
        _emit(_savings_table(result, yearly=args.yearly), args.output)
    return 0


def _cmd_compare(args) -> int:
    result = compare_refinance(
        balance_cents=dollars_to_cents(args.balance),
        old_annual_rate=args.old_rate / 100.0,
        old_remaining_months=args.old_months,
        new_annual_rate=args.new_rate / 100.0,
        new_term_months=args.new_months,
        closing_costs_cents=dollars_to_cents(args.closing_costs),
        costs_financed=args.finance_costs,
    )
    if args.format == "json":
        _emit(_compare_json(result), args.output)
    elif args.format == "csv":
        raise ValueError("compare does not produce a schedule; use --format table or json")
    else:
        _emit(_compare_table(result), args.output)
    return 0


def _cmd_rate(args) -> int:
    if args.apr is not None and args.ear is not None:
        raise ValueError("give only one of --apr and --ear")
    if args.apr is not None:
        ear = apr_to_ear(args.apr / 100.0, args.compounds)
        print(
            f"APR {args.apr:.6g}% compounded {args.compounds}x/yr "
            f"-> EAR {ear * 100:.6f}%"
        )
    elif args.ear is not None:
        apr = ear_to_apr(args.ear / 100.0, args.compounds)
        print(
            f"EAR {args.ear:.6g}% compounded {args.compounds}x/yr "
            f"-> APR {apr * 100:.6f}%"
        )
    else:
        raise ValueError("rate needs one of --apr or --ear")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="loan-calc",
        description="Loan amortization, extra-payment payoff, savings growth, "
        "refinance comparison, and APR/EAR conversion. Amounts in dollars, "
        "rates in percent per year.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("amortize", help="amortization schedule for a loan")
    p.add_argument("--principal", type=float, required=True, help="loan principal in dollars")
    p.add_argument("--rate", type=float, required=True, help="annual rate in percent, e.g. 6")
    p.add_argument("--months", type=int, required=True, help="term in months")
    _add_format_args(p)
    p.set_defaults(func=_cmd_amortize)

    p = sub.add_parser("payoff", help="extra-principal payoff analysis")
    p.add_argument("--principal", type=float, required=True)
    p.add_argument("--rate", type=float, required=True, help="annual rate in percent")
    p.add_argument("--months", type=int, required=True)
    p.add_argument("--extra", type=float, required=True, help="extra principal per month in dollars")
    _add_format_args(p)
    p.set_defaults(func=_cmd_payoff)

    p = sub.add_parser("savings", help="compound savings with monthly deposits")
    p.add_argument("--initial", type=float, default=0.0, help="starting balance in dollars")
    p.add_argument("--deposit", type=float, default=0.0, help="monthly deposit in dollars")
    p.add_argument("--target", type=float, default=None,
                   help="target future value in dollars; solves the required deposit")
    p.add_argument("--rate", type=float, required=True, help="annual rate in percent")
    p.add_argument("--months", type=int, required=True)
    p.add_argument("--yearly", action="store_true", help="show year-end rows only (table/csv)")
    _add_format_args(p)
    p.set_defaults(func=_cmd_savings)

    p = sub.add_parser("compare", help="refinance comparison")
    p.add_argument("--balance", type=float, required=True, help="remaining balance in dollars")
    p.add_argument("--old-rate", type=float, required=True, help="old annual rate in percent")
    p.add_argument("--old-months", type=int, required=True, help="months left on old loan")
    p.add_argument("--new-rate", type=float, required=True, help="new annual rate in percent")
    p.add_argument("--new-months", type=int, required=True, help="new loan term in months")
    p.add_argument("--closing-costs", type=float, default=0.0, help="closing costs in dollars")
    p.add_argument("--finance-costs", action="store_true",
                   help="finance closing costs into the new principal (default: upfront)")
    _add_format_args(p)
    p.set_defaults(func=_cmd_compare)

    p = sub.add_parser("rate", help="convert between APR and effective annual rate")
    p.add_argument("--apr", type=float, default=None, help="nominal APR in percent")
    p.add_argument("--ear", type=float, default=None, help="effective annual rate in percent")
    p.add_argument("--compounds", type=int, default=12, help="compounding periods per year")
    p.set_defaults(func=_cmd_rate)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
