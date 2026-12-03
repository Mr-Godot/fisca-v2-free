"""Fisca v2 Free: local-first Canadian tax and bookkeeping engine.

This package performs estimates only. It is not tax, legal, or accounting
advice and the authors are not accountants. Always verify every figure with
the official CRA / Revenu Quebec / provincial forms or a licensed professional.
"""

__version__ = "2.0.0"

DISCLAIMER_SHORT = (
    "NOT TAX ADVICE. Fisca v2 Free is an unofficial estimating tool provided "
    "AS IS, without warranty of any kind. Its authors are not accountants. "
    "Results may be incomplete or wrong; verify every figure against official "
    "CRA / Revenu Quebec / provincial forms or consult a licensed professional "
    "before filing."
)

DISCLAIMER_LONG = (
    DISCLAIMER_SHORT
    + " You remain solely responsible for your tax filings, sales tax "
    "remittances, and record keeping. Statutory tables are loaded from the "
    "bundled JSON files; rules that are not modeled (for example, refundable "
    "credits, carry-forwards, or province-specific reductions) are not included "
    "in the estimate. All processing happens locally on your machine; nothing "
    "is sent over the network."
)

__all__ = ["__version__", "DISCLAIMER_SHORT", "DISCLAIMER_LONG"]
