"""Standalone local-development / service entrypoint for the ThirdEye AI worker."""

import logging
import signal
import threading

from app.core.database import SessionLocal
from app.services.ai_worker_service import run_worker_loop


def main() -> None:
    """Run the continuous AI worker loop until interrupted."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    stop_event = threading.Event()

    def _handle_signal(_signum: int, _frame: object) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    run_worker_loop(
        SessionLocal,
        stop_event=stop_event,
        poll_interval_seconds=2.0,
    )


if __name__ == "__main__":
    main()
