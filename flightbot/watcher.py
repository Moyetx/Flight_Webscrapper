"""Recurring watch checks: re-scrape saved searches and notify on matches."""

from __future__ import annotations

import logging
from typing import List

from .config import Config
from .filters import apply_filters
from .models import Flight
from .notifier import notify_flights
from .scraper import ScraperError, search_flights
from .storage import Storage, Watch

logger = logging.getLogger(__name__)


def check_watch(config: Config, storage: Storage, watch: Watch) -> List[Flight]:
    """Re-run a single watch and return newly relevant matching flights.

    A watch "fires" when there are matching flights AND the cheapest matching
    price is at least as good as the last recorded best price (or it's the
    first run). The new best price is then persisted.
    """
    flights = search_flights(watch.params, fetch_mode=config.scraper_fetch_mode)
    matches = apply_filters(flights, watch.params)
    if not matches:
        return []

    priced = [f.price for f in matches if f.price > 0]
    best_price = min(priced) if priced else 0.0

    # Only notify on the first run or when the price did not get worse.
    should_notify = (
        watch.last_best_price is None
        or best_price == 0.0
        or best_price <= watch.last_best_price
    )
    if best_price:
        storage.update_best_price(watch.id, best_price)

    return matches if should_notify else []


def run_all_watches(
    config: Config,
    storage: Storage,
    send_telegram,
) -> None:
    """Iterate over every saved watch, notifying via Telegram and email.

    `send_telegram(chat_id, text)` is a callable provided by the bot layer.
    """
    for watch in storage.list_watches():
        try:
            matches = check_watch(config, storage, watch)
        except ScraperError as exc:
            logger.warning("Watch %s scrape failed: %s", watch.id, exc)
            continue
        if not matches:
            continue

        top = matches[:5]
        header = f"🔔 Watch #{watch.id} — new matches!\n\n{watch.params.human_summary()}\n"
        body = header + "\n\n" + "\n\n".join(f.human_line() for f in top)
        try:
            send_telegram(watch.chat_id, body)
        except Exception:  # noqa: BLE001
            logger.exception("Failed to send Telegram alert for watch %s", watch.id)

        if watch.email and config.email.is_configured:
            try:
                notify_flights(config.email, watch.email, watch.params, top)
            except Exception:  # noqa: BLE001
                logger.exception("Failed to email alert for watch %s", watch.id)
