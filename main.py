#!/usr/bin/env python3
"""Entry point: start the Flight Webscrapper Telegram bot."""

from __future__ import annotations

import logging
import sys

from flightbot.bot import build_application
from flightbot.config import load_config


def main() -> int:
    logging.basicConfig(
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        level=logging.INFO,
    )
    config = load_config()
    if not config.telegram_token:
        print(
            "ERROR: TELEGRAM_BOT_TOKEN is not set.\n"
            "Copy .env.example to .env and add your bot token "
            "(get one from @BotFather on Telegram).",
            file=sys.stderr,
        )
        return 1

    app = build_application(config)
    logging.getLogger(__name__).info("Bot starting… press Ctrl+C to stop.")
    app.run_polling()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
