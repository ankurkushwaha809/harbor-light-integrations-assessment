"""Current time for integration code.

In Azure this is just the real clock. Locally, run.py sets a simulated "now" so a
nightly run for Oct 14 behaves as if it is 02:00 on Oct 15.
"""
from datetime import datetime, timezone

_now = None


def set_now(dt_utc):
    global _now
    _now = dt_utc


def now():
    """Current time as an aware UTC datetime."""
    return _now or datetime.now(timezone.utc)
