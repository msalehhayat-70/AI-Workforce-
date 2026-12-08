"""Worker chalane ke liye:  python -m app.worker   (backend/ folder se, Postgres chalta ho)
Ek se zyada worker alag terminals mein chalana bilkul theek hai: queue unhein ek task do baar nahi deti."""
import logging
import signal
import threading

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.session import get_sessionmaker
from app.worker.handlers import make_demo_handler
from app.worker.queue import DbQueue
from app.worker.runner import Worker


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    queue = DbQueue(
        get_sessionmaker(), max_attempts=settings.worker_max_attempts, lease_seconds=settings.worker_lease_seconds
    )
    worker = Worker(
        queue,
        make_demo_handler(settings.worker_demo_step_seconds),
        max_attempts=settings.worker_max_attempts,
        poll_seconds=settings.worker_poll_seconds,
    )
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())  # Ctrl+C par maujooda task khatam kar ke band
    logging.getLogger("aiw.worker").info("using demo handler (no AI agents yet)")
    worker.run_forever(stop)


if __name__ == "__main__":
    main()
