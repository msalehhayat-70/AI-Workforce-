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
from app.agents.analyst import DataAnalystAgent
from app.agents.developer import DeveloperAgent
from app.agents.seo import SEOAgent
from app.agents.qa import QAReviewer
from app.agents.research import ResearchAgent
from app.agents.writer import ContentAgent
from app.agents.router import AgentRouter
from app.data.store import DbFileStore
from app.graph.runner import SimulatedRunner
from app.graph.resume_store import DbResumeStore
from app.graph.store import DbStepSink
from app.manager.handler import make_manager_handler
from app.manager.planner import Planner
from app.search.errors import SearchNotConfigured
from app.search.providers import build_search
from app.manager.store import DbPlanStore
from app.delivery.pump import DeliveryPump
from app.delivery.senders import EmailSender, SmtpConfig, WebhookSender
from app.delivery.store import DbDeliveryStore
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

    tkey = settings.tavily_api_key
    try:
        search = build_search(
            settings.search_provider,
            api_key=tkey.get_secret_value() if tkey else None,
            timeout=settings.search_timeout_seconds,
        )
    except SearchNotConfigured as exc:
        log.error("Search is not configured: %s", exc.user_message)
        sys.exit(2)
    log.info("search ready", extra={"provider": search.name})
    simulated = SimulatedRunner(settings.worker_demo_step_seconds)
    file_store = DbFileStore(sessions, settings.upload_dir)

    queue = DbQueue(sessions, max_attempts=settings.worker_max_attempts, lease_seconds=settings.worker_lease_seconds)
    worker = Worker(
        queue,
        make_manager_handler(
            Planner(gateway),
            DbPlanStore(sessions),
            None,
            lambda claim: DbStepSink(sessions, claim),
            max_parallel=settings.worker_max_parallel_steps,
            files=file_store,
            resume=DbResumeStore(sessions),
            runner_factory=lambda claim, plan: AgentRouter(
                {
                    **(
                        {"data_analyst": DataAnalystAgent(gateway, file_store, task_id=claim.id)}
                        if file_store.for_task(claim.id) is not None  # file nahi to analyst simulated hi rehta hai
                        else {}
                    ),
                    "seo": SEOAgent(gateway, request=claim.request, task_id=claim.id),  # audit code se hota hai, fake model par bhi asli
                    **({"developer": DeveloperAgent(gateway, task_id=claim.id)} if gateway.provider.name != "fake" else {}),  # fake model code nahi likh sakta: simulated
                    "research": ResearchAgent(gateway, search, task_id=claim.id, results_per_query=settings.search_results_per_query),
                    "content": ContentAgent(gateway, QAReviewer(gateway, task_id=claim.id), plan, task_id=claim.id),
                },
                simulated,
            ),
        ),
        max_attempts=settings.worker_max_attempts,
        poll_seconds=settings.worker_poll_seconds,
        heartbeat_seconds=settings.worker_lease_seconds / 3,  # lambi LLM call ke dauran bhi lease zinda
    )
    email = (
        EmailSender(SmtpConfig(settings.smtp_host or "", settings.smtp_port, settings.smtp_username,
                               settings.smtp_password.get_secret_value() if settings.smtp_password else None, settings.smtp_security, settings.smtp_from or ""))
        if settings.email_enabled else None
    )
    try:
        webhook = (
            WebhookSender(settings.delivery_webhook_url or "", settings.delivery_webhook_secret.get_secret_value(), allow_insecure_localhost=settings.delivery_allow_insecure_localhost)
            if settings.webhook_enabled and settings.delivery_webhook_secret else None
        )
    except ValueError as exc:
        log.error("Webhook delivery is not configured correctly: %s", exc)
        sys.exit(2)
    log.info("delivery ready", extra={"email": email is not None, "webhook": webhook is not None})
    stop = threading.Event()
    pump = DeliveryPump(DbDeliveryStore(sessions), email=email, webhook=webhook, lease_seconds=settings.delivery_lease_seconds, poll_seconds=settings.delivery_poll_seconds)
    threading.Thread(target=pump.run_forever, args=(stop,), name="aiw-delivery", daemon=True).start()  # sirf approved rows bhejta hai
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())  # Ctrl+C par maujooda task khatam kar ke band
    log.info("manager handler ready (research, data analysis, and writing with QA run for real; other agents are still simulated)")
    worker.run_forever(stop)


if __name__ == "__main__":
    main()
