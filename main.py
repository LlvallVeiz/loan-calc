#!/usr/bin/env python3
"""Entry point: ``python3 main.py <subcommand> ...`` (see --help)."""

from loancalc.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
