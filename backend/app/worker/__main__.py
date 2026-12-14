"""Worker chalane ke liye:  python -m app.worker   (backend/ folder se, Postgres chalta ho)
Ek se zyada worker alag terminals mein chalana bilkul theek hai: queue unhein ek task do baar nahi deti."""
import logging
import signal
import sys
import threading

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.session import get_sessionmaker
from app.llm.errors import ProviderNotConfigured
from app.llm.factory import build_gateway
from app.llm.store import DbUsageStore
from app.graph.runner import SimulatedRunner
from app.graph.store import DbStepSink
from app.manager.handler import make_manager_handler
from app.manager.planner import Planner
from app.manager.store import DbPlanStore
from app.worker.queue import DbQueue
from app.worker.runner import Worker


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    log = logging.getLogger("aiw.worker")
    sessions = get_sessionmaker()

    key = {"gemini": settings.gemini_api_key, "anthropic": settings.anthropic_api_key}.get(settings.llm_provider)
    try:
        gateway = build_gateway(
            provider_name=settings.llm_provider,
            model=settings.llm_model,
            api_key=key.get_secret_value() if key else None,
            prices=settings.llm_prices,
            store=DbUsageStore(sessions),
            timeout=settings.llm_timeout_seconds,
            max_attempts=settings.llm_max_attempts,
            backoff_base=settings.llm_backoff_base_seconds,
        )
    except ProviderNotConfigured as exc:
        log.error("LLM gateway is not configured: %s", exc)
        sys.exit(2)
    log.info("llm gateway ready", extra={"provider": gateway.provider.name, "model": gateway.default_model})

    queue = DbQueue(sessions, max_attempts=settings.worker_max_attempts, lease_seconds=settings.worker_lease_seconds)
    worker = Worker(
        queue,
        make_manager_handler(
            Planner(gateway),
            DbPlanStore(sessions),
            SimulatedRunner(settings.worker_demo_step_seconds),
            lambda claim: DbStepSink(sessions, claim),
            max_parallel=settings.worker_max_parallel_steps,
        ),
        max_attempts=settings.worker_max_attempts,
        poll_seconds=settings.worker_poll_seconds,
        heartbeat_seconds=settings.worker_lease_seconds / 3,  # lambi LLM call ke dauran bhi lease zinda
    )
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())  # Ctrl+C par maujooda task khatam kar ke band
    log.info("manager handler ready (plans, then simulates the steps; agents are not connected yet)")
    worker.run_forever(stop)


if __name__ == "__main__":
    main()
