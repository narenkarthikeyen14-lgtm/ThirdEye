"""Standalone CLI entrypoint for the ThirdEye backend AI worker."""

from __future__ import annotations

import argparse
import logging
import time

from app.core.database import SessionLocal
from app.services.ai_worker_service import run_once

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("thirdeye.worker")


def main() -> int:
    parser = argparse.ArgumentParser(description="ThirdEye standalone AI analysis worker.")
    parser.add_argument("--once", action="store_true", help="Process at most one queued job and exit.")
    parser.add_argument("--poll-interval", type=float, default=3.0, help="Seconds between queue polls.")
    args = parser.parse_args()

    if args.once:
        res = run_once(SessionLocal)
        if res is None:
            logger.info("No eligible queued AI analysis records found.")
        else:
            logger.info("Processed %s -> %s", res.analysis_code, res.processing_status)
        return 0

    logger.info("Starting ThirdEye AI worker loop (concurrency=1, poll=%.1fs).", args.poll_interval)
    try:
        while True:
            res = run_once(SessionLocal)
            if res is None:
                time.sleep(args.poll_interval)
            else:
                logger.info("Processed %s -> %s", res.analysis_code, res.processing_status)
    except KeyboardInterrupt:
        logger.info("ThirdEye AI worker stopped.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
