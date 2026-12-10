"""Illustrative tax on a single redemption in the goal year (section 6.4). Rules dated in docs/METHODS.md.

- Equity-oriented funds: LTCG 12.5% on gains above Rs 1.25 lakh per year (Finance Act 2024; unchanged in Budget 2026).
- Debt funds bought on or after 1 Apr 2023: gains taxed at the investor's slab rate.
"""

from __future__ import annotations

import numpy as np

EQUITY_LTCG_RATE = 0.125
EQUITY_LTCG_EXEMPTION = 125_000.0
DEFAULT_SLAB_RATE = 0.30
RULES_AS_OF = "2026-02-01"
RULES_TEXT = (
    "Equity: 12.5% on long-term gains above Rs 1.25 lakh. Debt funds bought after 1 Apr 2023: gains at your slab "
    f"rate. Rules as of {RULES_AS_OF}. Illustrative only; confirm with a tax professional."
)


def equity_tax(gain):
    return EQUITY_LTCG_RATE * np.maximum(0.0, np.asarray(gain, dtype=float) - EQUITY_LTCG_EXEMPTION)


def debt_tax(gain, slab_rate: float = DEFAULT_SLAB_RATE):
    return slab_rate * np.maximum(0.0, np.asarray(gain, dtype=float))


def total_tax(E, D, basis_E, basis_D, slab_rate: float = DEFAULT_SLAB_RATE):
    return equity_tax(np.asarray(E) - basis_E) + debt_tax(np.asarray(D) - basis_D, slab_rate)
