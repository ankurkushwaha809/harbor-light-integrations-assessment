"""Run Harbor Light integrations locally.

Starts the mock APIs in-process, sets their simulated clock, and runs the
function(s) the way Azure would.

  python run.py gl --date 2026-10-14              run the nightly GL job for one night
  python run.py gl --from 2026-10-01 --to 2026-10-31
  python run.py gl --date 2026-10-14 --at 2026-10-15T09:12   (manual re-run at a given local time)
  python run.py caging            run your caging intake (Part 2) nightly for Nov 9 to 13
  python run.py caging --to 2026-11-11 --once                a single run as of Nov 11, 23:00
  python run.py reset             restore state/ to the production history you inherited
  python run.py reset --empty     wipe state/ (empty ledger, no run history)
  python run.py mocks             run the mock APIs until Ctrl+C (to explore with curl/Postman)

Simulated time: a nightly run for date D executes at 02:00 Harbor Light local time on D+1.
"""
import argparse
import shutil
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from mocks import server  # noqa: E402
from shared.config import load_config  # noqa: E402
from shared import clock  # noqa: E402
from shared.functions_host import drain_queue  # noqa: E402

TZ = ZoneInfo(load_config()["timezone"])
STATE, SEED = ROOT / "state", ROOT / "state_seed"


def set_clock(dt_utc):
    """Simulated time for both the mock APIs and our own code (shared/clock.py)."""
    server.set_clock(dt_utc)
    clock.set_now(dt_utc)


def _local(s):
    return datetime.fromisoformat(s).replace(tzinfo=TZ).astimezone(timezone.utc)


def run_gl(run_date, at=None):
    from integrations.gl_posting import timer, worker
    when = _local(at) if at else datetime(run_date.year, run_date.month, run_date.day, 2, 0,
                                          tzinfo=TZ).astimezone(timezone.utc) + timedelta(days=1)
    set_clock(when)
    print(f"--- GL run for {run_date} at {when.astimezone(TZ):%Y-%m-%d %H:%M %Z}")
    run_id = timer.run(run_date)
    drain_queue(timer.QUEUE, worker.handle)
    if run_id:
        timer.finalize_run(run_date, run_id)


def dates(a, b):
    d = a
    while d <= b:
        yield d
        d += timedelta(days=1)


def main():
    if len(sys.argv) == 1:
        print(__doc__)
        return
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gl")
    g.add_argument("--date", type=date.fromisoformat)
    g.add_argument("--from", dest="frm", type=date.fromisoformat)
    g.add_argument("--to", type=date.fromisoformat)
    g.add_argument("--at", help="local time of a manual run, e.g. 2026-10-15T09:12")
    c = sub.add_parser("caging")
    c.add_argument("--from", dest="frm", type=date.fromisoformat, default=date(2026, 11, 9))
    c.add_argument("--to", type=date.fromisoformat, default=date(2026, 11, 13))
    c.add_argument("--once", action="store_true", help="a single run at the end of --to instead of nightly")
    r = sub.add_parser("reset")
    r.add_argument("--empty", action="store_true")
    sub.add_parser("mocks")
    a = p.parse_args()

    if a.cmd == "reset":
        if STATE.exists():
            shutil.rmtree(STATE)
        if not a.empty:
            shutil.copytree(SEED, STATE)
        print("state reset to", "empty" if a.empty else "inherited production history")
        return

    server.start_all()
    if a.cmd == "gl":
        if a.date:
            run_gl(a.date, a.at)
        elif a.frm and a.to:
            for d in dates(a.frm, a.to):
                run_gl(d)
        else:
            p.error("gl needs --date or --from/--to")
    elif a.cmd == "caging":
        from integrations.caging_intake import timer as caging
        # Nightly, like production: each night runs at 23:00 local and sees what MailPoint had
        # published by then. The window passed in always starts at --from.
        nights = [a.to] if a.once else list(dates(a.frm, a.to))
        for night in nights:
            set_clock(datetime(night.year, night.month, night.day, 23, 0, tzinfo=TZ).astimezone(timezone.utc))
            print(f"--- Caging run for {a.frm}..{night} at {night} 23:00 local")
            caging.run(a.frm, night)
    elif a.cmd == "mocks":
        server.set_clock(datetime(2026, 11, 14, 12, 0, tzinfo=timezone.utc))
        print("Virtuous  http://127.0.0.1:8701   (Authorization: Bearer hl-virtuous-sandbox-key)")
        print("LedgerOne http://127.0.0.1:8702   (X-Api-Key: hl-ledgerone-sandbox)")
        print("MailPoint http://127.0.0.1:8703   (Authorization: Token mp-sandbox-harborlight)")
        print("Ctrl+C to stop")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
    server.stop_all()


if __name__ == "__main__":
    main()
