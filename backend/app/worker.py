"""Background worker: delivers outbox events to automation rules.

Usage (from backend/):  uv run python -m app.worker [--once]
Run several copies safely: rows are claimed with FOR UPDATE SKIP LOCKED.
"""

import argparse
import logging
import signal
import time

import app.main  # noqa: F401  (registers models and event handlers)
from app.core.database import SessionLocal
from app.core.logging import configure_logging
from app.modules.automation.worker import process_batch

log = logging.getLogger("medops.worker")
_running = True


def _stop(signum, _frame) -> None:
    global _running
    _running = False
    log.info("shutdown requested", extra={"signal": signum})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--once", action="store_true", help="process due events once and exit")
    parser.add_argument("--interval", type=float, default=2.0, help="seconds between polls")
    args = parser.parse_args()
    configure_logging()
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    log.info("worker started", extra={"interval_s": args.interval})
    while _running:
        result = process_batch(SessionLocal, limit=100)
        if result.processed or result.retried or result.failed:
            log.info("batch", extra={"processed": result.processed, "retried": result.retried,
                                     "failed": result.failed})  # fmt: skip
        if args.once:
            break
        time.sleep(args.interval)
    log.info("worker stopped")


if __name__ == "__main__":
    main()
