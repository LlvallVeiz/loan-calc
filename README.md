# loan-calc — Loan & Savings Calculator

A small, dependency-free Python 3.12 CLI for everyday loan and savings math:

- **Amortization schedules** — level monthly payment, per-month principal/interest/balance, totals.
- **Extra-payment payoff analysis** — payoff month, interest saved, months saved vs. the baseline loan.
- **Savings growth** — compound interest with regular monthly deposits, per-month or per-year schedule, and a solver for the deposit needed to hit a target.
- **Refinance comparison** — old loan vs. new loan: monthly savings, break-even month, total-interest and common-horizon comparisons.
- **APR ⇄ effective annual rate (EAR)** conversion.
- **CSV and JSON export** of every schedule.

Standard library only. No installation step.

## Quick start

```bash
python3 main.py amortize --principal 100000 --rate 6 --months 360
python3 main.py payoff   --principal 100000 --rate 6 --months 360 --extra 200
python3 main.py savings  --initial 1000 --deposit 200 --rate 5 --months 120 --yearly
python3 main.py savings  --target 50000 --initial 1000 --rate 5 --months 120
python3 main.py compare  --balance 80000 --old-rate 7 --old-months 240 \
                         --new-rate 5.5 --new-months 240 --closing-costs 3000
python3 main.py rate     --apr 12 --compounds 12
```

Amounts on the CLI are **dollars**; rates are **percent per year** (`6` means 6%/yr).
Add `--format csv` or `--format json` to any schedule command, and `--output FILE`
to write to a file instead of stdout. `python3 main.py <subcommand> --help` lists
every flag.

## Money & rounding policy

All money inside the package is **integer cents** (`$599.55` is `59955`), so
schedules never accumulate floating-point drift. Rounding is
**round-half-even** ("banker's rounding": ties go to the even cent), applied:

1. to the monthly payment (closed-form value → nearest cent),
2. to each period's interest: `interest = round_half_even(balance × r)`,
3. and the **final payment absorbs the residual** (`payment = balance + interest`
   in the last month), so every schedule ends at a balance of exactly `0` and the
   principal components sum to the original principal to the cent.

Half-even rounding avoids the systematic upward bias that round-half-up would
introduce over hundreds of periods.

## Formulas

Notation: `P` principal, `r = annual_rate / 12` monthly rate, `n` months.

### Monthly payment (annuity formula)

```
PMT = P · r · (1 + r)^n / ((1 + r)^n − 1)     (r > 0)
PMT = P / n                                   (r = 0)
```

Each month: `interest = round_half_even(balance · r)`,
`principal = PMT − interest`, `balance −= principal` (final month adjusted as above).

### Extra payments

The extra amount is added to principal every month. The loan pays off in the
first month where the remaining balance fits inside `regular principal + extra`;
interest saved and months saved are measured against the no-extra baseline.

### Savings (ordinary annuity)

Each month, in order: interest accrues on the balance, then the deposit lands
(so a deposit starts earning interest the following month). The closed form of
the same stream, before per-period cent rounding, is

```
FV = P · (1 + r)^n + D · ((1 + r)^n − 1) / r     (r > 0)
FV = P + D · n                                   (r = 0)
```

The month-by-month simulation is the authoritative output; per-period rounding
can move it a few cents from the closed form. The required-deposit solver starts
from `D = (FV − P(1+r)^n) · r / ((1+r)^n − 1)` and then adjusts by single cents
against the simulation, so the returned deposit is the exact minimum under the
rounding policy above.

### APR ⇄ EAR

```
EAR = (1 + APR / m)^m − 1
APR = m · ((1 + EAR)^(1/m) − 1)
```

with `m` compounding periods per year.

### Refinance comparison

- Old payment: annuity payment on the remaining balance/rate/months.
- New principal: balance, plus closing costs if they are financed
  (`--finance-costs`); otherwise closing costs are an upfront cash outlay.
- **Monthly savings** = old payment − new payment.
- **Break-even month**: first month where cumulative monthly savings cover the
  upfront closing costs (`ceil(costs / monthly_savings)`). Financed costs have no
  upfront outlay, so break-even is month 1 whenever the new payment is lower —
  the financed costs still appear in the new principal and its total interest.
  If the new payment is not lower, break-even is reported as *never*.
- **Full-term interest comparison**: total remaining interest on each loan over
  its own full term. Beware: stretching the term can raise total interest even
  at a lower rate.
- **Common-horizon net benefit**: at `min(old_months, new_months)`, each side is
  charged *payments made so far + balance still owed* (a dollar owed is a dollar
  of cost), plus upfront closing costs on the new side. This is the fair
  like-for-like figure when the two terms differ.

## Worked examples (verified output)

**Mortgage payment.** $100,000 at 6%/yr over 360 months:

```
Monthly payment: $599.55
```

**Small amortization.** $1,200 at 6%/yr over 12 months → payment $103.28,
total interest $39.32; the final payment is $103.24 (residual adjustment) and
the balance ends at exactly $0.00. Full table: `examples/amortize-1200.txt`.

**Extra payments.** Adding $200/month to the $100,000 / 6% / 360-month loan
pays it off in month **197** instead of 360, saving **$58,451.66** of interest
and **163 months**.

**Savings.** $1,000 initial + $200/month at 5%/yr for 120 months →
future value **$32,703.44** ($24,000 deposited, $7,703.44 interest).

**Deposit solver.** Reaching $50,000 in 120 months at 5%/yr from $1,000
requires **$311.39/month** (lands at $50,000.32; $311.38 would fall short).

**Refinance.** $80,000 remaining at 7% with 240 months left, refinanced to
5.5% / 240 months with $3,000 upfront closing costs: payment drops from
$620.24 to $550.31 (**$69.93/month saved**), break-even at **month 43**,
full-term interest saved **$16,782.89**, common-horizon net benefit
**$13,782.89**.

**Rate conversion.** APR 12% compounded monthly → EAR **12.682503%**
(`(1.01)^12 − 1`).

## Project layout

```
main.py                  CLI entry point: python3 main.py ...
loancalc/
  __init__.py            public API re-exports
  money.py               integer cents, round-half-even, formatting
  amortization.py        monthly payment, schedules, extra-payment analysis
  savings.py             savings growth, deposit solver, APR/EAR conversion
  refinance.py           refinance comparison & break-even
  export.py              CSV / JSON serialization of schedules
  cli.py                 argparse subcommands: amortize, payoff, savings, compare, rate
tests/
  test_amortization.py   PMT known value, schedule invariants, r=0, extra payments
  test_savings.py        FV hand-checks, solver exactness, APR/EAR
  test_refinance.py      hand-computable break-even case, horizon logic
  test_export_cli.py     CSV/JSON shapes + CLI smoke tests via subprocess
examples/                sample outputs generated by the CLI
```

## Running the tests

```bash
python3 -m unittest discover -s tests -v
```

55 tests, all passing. Highlights of what is pinned down:

- PMT: $100,000 at 6%/yr over 360 months = **59955 cents** ($599.55).
- Schedule principal components sum exactly to the principal; final balance 0;
  payment = principal + interest in every row.
- `r = 0` edge case: payment `P/n`, zero interest, residual absorbed by the
  final payment (e.g. $100.00/3 → 33.33, 33.33, 33.34).
- Extra payments: $1,200 at 0% with $100 extra/month pays off in exactly
  month 6; on the 30-year mortgage extra payments shorten the term and save
  interest.
- Savings FV checked against a hand-computed 3-month case, an independent
  re-implementation of the rounding loop, and the closed-form annuity formula.
- EAR: APR 12% monthly = 12.682503…%; APR→EAR→APR round-trips.
- Refinance break-even on a hand-computable zero-rate case (month 3), plus
  financed-costs and never-breaks-even cases.
- CSV header/row-count and JSON structure; CLI smoke tests for every
  subcommand; invalid inputs (negative principal/rate, zero term) rejected
  with clear errors and exit code 2.

## Library use

```python
from loancalc import amortization_schedule, dollars_to_cents, format_money

result = amortization_schedule(dollars_to_cents(100_000), 0.06, 360)
print(format_money(result.monthly_payment_cents))  # $599.55
print(format_money(result.total_interest_cents))   # $115,838.45
```

Rates in the library API are fractions (`0.06` = 6%/yr); amounts are integer
cents. Invalid inputs raise `ValueError` with a message naming the offending
field.
