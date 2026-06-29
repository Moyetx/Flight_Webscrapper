"""Telegram bot: conversational flight search + watch management."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from telegram import KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from .config import Config
from .filters import apply_filters
from .models import SearchParams, SeatClass, StopPreference, TripType
from .scraper import ScraperError, search_flights
from .storage import Storage
from .watcher import run_all_watches

logger = logging.getLogger(__name__)

# Conversation states
(
    ORIGIN,
    DESTINATION,
    TRIP_TYPE,
    DEPART_DATE,
    RETURN_DATE,
    SEAT_CLASS,
    STOPS,
    MULTI_AIRLINE,
    AIRLINES,
    MAX_PRICE,
    MIN_PRICE,
    FINAL_ACTION,
    EMAIL,
) = range(13)

SKIP_WORDS = {"skip", "any", "none", "no", "-"}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _kb(rows: list[list[str]]) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [[KeyboardButton(text) for text in row] for row in rows],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def _parse_date(text: str) -> Optional[str]:
    """Accept several common date formats, return canonical YYYY-MM-DD."""
    text = text.strip()
    formats = ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%B %d %Y", "%b %d %Y", "%d %B %Y"]
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _params(context: ContextTypes.DEFAULT_TYPE) -> SearchParams:
    if "params" not in context.user_data:
        context.user_data["params"] = SearchParams()
    return context.user_data["params"]


# --------------------------------------------------------------------------- #
# Simple commands
# --------------------------------------------------------------------------- #
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "👋 *Welcome to the Flight Webscrapper bot!*\n\n"
        "I search real flights and let you filter by airline, dates, price, "
        "stops and more — then I can watch a route and alert you by Telegram "
        "and email when good matches appear.\n\n"
        "*Commands*\n"
        "/search – find flights now\n"
        "/watch – save a recurring watch with alerts\n"
        "/watches – list your saved watches\n"
        "/delwatch <id> – delete a watch\n"
        "/cancel – stop the current step\n"
        "/help – show this help",
        parse_mode=ParseMode.MARKDOWN,
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await cmd_start(update, context)


async def cmd_watches(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    storage: Storage = context.application.bot_data["storage"]
    watches = storage.list_watches(update.effective_chat.id)
    if not watches:
        await update.message.reply_text("You have no saved watches. Use /watch to create one.")
        return
    chunks = []
    for w in watches:
        email = f"\n   ✉️ {w.email}" if w.email else ""
        chunks.append(f"*Watch #{w.id}*\n{w.params.human_summary()}{email}")
    await update.message.reply_text(
        "\n\n".join(chunks) + "\n\nDelete one with /delwatch <id>",
        parse_mode=ParseMode.MARKDOWN,
    )


async def cmd_delwatch(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    storage: Storage = context.application.bot_data["storage"]
    if not context.args:
        await update.message.reply_text("Usage: /delwatch <id>")
        return
    try:
        watch_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("The id must be a number, e.g. /delwatch 3")
        return
    if storage.delete_watch(watch_id, update.effective_chat.id):
        await update.message.reply_text(f"🗑 Deleted watch #{watch_id}.")
    else:
        await update.message.reply_text("No such watch (or it isn't yours).")


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    await update.message.reply_text("Cancelled.", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END


# --------------------------------------------------------------------------- #
# Conversation flow
# --------------------------------------------------------------------------- #
async def start_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    context.user_data["mode"] = "search"
    _params(context)
    await update.message.reply_text(
        "Let's find flights! ✈️\n\nWhich airport are you flying *from*? "
        "(IATA code, e.g. JFK)\n\nType /cancel anytime to stop.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=ReplyKeyboardRemove(),
    )
    return ORIGIN


async def start_watch(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    context.user_data["mode"] = "watch"
    _params(context)
    await update.message.reply_text(
        "Let's set up a *watch* 🔔\n\nWhich airport are you flying *from*? "
        "(IATA code, e.g. JFK)\n\nType /cancel anytime to stop.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=ReplyKeyboardRemove(),
    )
    return ORIGIN


async def got_origin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    _params(context).origin = update.message.text.strip().upper()
    await update.message.reply_text("And which airport are you flying *to*? (e.g. LAX)",
                                    parse_mode=ParseMode.MARKDOWN)
    return DESTINATION


async def got_destination(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    _params(context).destination = update.message.text.strip().upper()
    await update.message.reply_text(
        "One-way or round-trip?",
        reply_markup=_kb([["One-way", "Round-trip"]]),
    )
    return TRIP_TYPE


async def got_trip_type(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    choice = update.message.text.strip().lower()
    params = _params(context)
    params.trip_type = TripType.ROUND_TRIP if "round" in choice else TripType.ONE_WAY
    await update.message.reply_text(
        "📅 What's your *departure date*?\n"
        "Use YYYY-MM-DD (e.g. 2026-07-15) or DD/MM/YYYY.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=ReplyKeyboardRemove(),
    )
    return DEPART_DATE


async def got_depart_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    parsed = _parse_date(update.message.text)
    if not parsed:
        await update.message.reply_text("I couldn't read that date. Try YYYY-MM-DD, e.g. 2026-07-15.")
        return DEPART_DATE
    params = _params(context)
    params.departure_date = parsed
    if params.trip_type == TripType.ROUND_TRIP:
        await update.message.reply_text("📅 And your *return date*?",
                                        parse_mode=ParseMode.MARKDOWN)
        return RETURN_DATE
    return await ask_seat_class(update, context)


async def got_return_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    parsed = _parse_date(update.message.text)
    if not parsed:
        await update.message.reply_text("I couldn't read that date. Try YYYY-MM-DD.")
        return RETURN_DATE
    _params(context).return_date = parsed
    return await ask_seat_class(update, context)


async def ask_seat_class(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text(
        "🎟 Which cabin class?",
        reply_markup=_kb([["Economy", "Premium economy"], ["Business", "First"]]),
    )
    return SEAT_CLASS


async def got_seat_class(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip().lower()
    mapping = {
        "economy": SeatClass.ECONOMY,
        "premium economy": SeatClass.PREMIUM_ECONOMY,
        "business": SeatClass.BUSINESS,
        "first": SeatClass.FIRST,
    }
    _params(context).seat_class = mapping.get(text, SeatClass.ECONOMY)
    await update.message.reply_text(
        "🛫 Stops preference?",
        reply_markup=_kb([["Any", "Nonstop only", "With layovers"]]),
    )
    return STOPS


async def got_stops(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip().lower()
    if "nonstop" in text or "direct" in text:
        _params(context).stops = StopPreference.NONSTOP
    elif "layover" in text:
        _params(context).stops = StopPreference.LAYOVER
    else:
        _params(context).stops = StopPreference.ANY
    await update.message.reply_text(
        "Allow itineraries combining *multiple airlines*?",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=_kb([["Yes, allow", "No, single airline"]]),
    )
    return MULTI_AIRLINE


async def got_multi_airline(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip().lower()
    _params(context).allow_multiple_airlines = not text.startswith("no")
    await update.message.reply_text(
        "🏢 Any preferred *airlines*? List names separated by commas "
        "(e.g. `Delta, United`), or type *skip* for any airline.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=ReplyKeyboardRemove(),
    )
    return AIRLINES


async def got_airlines(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text.lower() not in SKIP_WORDS:
        _params(context).airlines = [a.strip() for a in text.split(",") if a.strip()]
    await update.message.reply_text(
        "💰 Maximum price (in USD)? Type a number, or *skip* for no limit.",
        parse_mode=ParseMode.MARKDOWN,
    )
    return MAX_PRICE


async def got_max_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text.lower() not in SKIP_WORDS:
        try:
            _params(context).max_price = float(text.replace("$", "").replace(",", ""))
        except ValueError:
            await update.message.reply_text("Please send a number, or *skip*.",
                                            parse_mode=ParseMode.MARKDOWN)
            return MAX_PRICE
    await update.message.reply_text(
        "💵 Minimum price (USD)? Usually you can *skip* this.",
        parse_mode=ParseMode.MARKDOWN,
    )
    return MIN_PRICE


async def got_min_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text.lower() not in SKIP_WORDS:
        try:
            _params(context).min_price = float(text.replace("$", "").replace(",", ""))
        except ValueError:
            await update.message.reply_text("Please send a number, or *skip*.",
                                            parse_mode=ParseMode.MARKDOWN)
            return MIN_PRICE

    params = _params(context)
    await update.message.reply_text(
        "Here's your search:\n\n" + params.human_summary(),
        reply_markup=ReplyKeyboardRemove(),
    )

    if context.user_data.get("mode") == "watch":
        await update.message.reply_text(
            "✉️ Send an *email address* for alerts, or *skip* to get "
            "Telegram alerts only.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return EMAIL

    return await run_search_and_reply(update, context)


async def got_email(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    email = None if text.lower() in SKIP_WORDS else text
    storage: Storage = context.application.bot_data["storage"]
    config: Config = context.application.bot_data["config"]
    params = _params(context)
    watch_id = storage.add_watch(update.effective_chat.id, params, email)
    interval = config.watch_interval_minutes
    await update.message.reply_text(
        f"✅ Saved as *watch #{watch_id}*. I'll re-check every "
        f"{interval} minutes and alert you here"
        + (f" and at {email}" if email else "")
        + ".\n\nRunning a first search now…",
        parse_mode=ParseMode.MARKDOWN,
    )
    await run_search_and_reply(update, context)
    context.user_data.clear()
    return ConversationHandler.END


async def run_search_and_reply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    config: Config = context.application.bot_data["config"]
    params = _params(context)
    await update.message.reply_text("🔎 Searching flights… this can take a moment.")
    try:
        flights = search_flights(params, fetch_mode=config.scraper_fetch_mode)
    except ScraperError as exc:
        await update.message.reply_text(f"⚠️ {exc}")
        context.user_data.clear()
        return ConversationHandler.END

    matches = apply_filters(flights, params)
    if not matches:
        await update.message.reply_text(
            "No flights matched all your filters. Try widening the price range "
            "or stops preference."
        )
        context.user_data.clear()
        return ConversationHandler.END

    top = matches[:8]
    text = f"Found *{len(matches)}* matching flight(s). Top results:\n\n"
    text += "\n\n".join(f.human_line() for f in top)
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)
    context.user_data.clear()
    return ConversationHandler.END


# --------------------------------------------------------------------------- #
# Scheduled job
# --------------------------------------------------------------------------- #
async def _watch_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    config: Config = context.application.bot_data["config"]
    storage: Storage = context.application.bot_data["storage"]

    async def send_telegram(chat_id: int, text: str) -> None:
        await context.bot.send_message(chat_id=chat_id, text=text)

    # run_all_watches is synchronous; we pass a sync wrapper that schedules sends.
    import asyncio

    loop = asyncio.get_running_loop()

    def sync_send(chat_id: int, text: str) -> None:
        asyncio.run_coroutine_threadsafe(send_telegram(chat_id, text), loop)

    await asyncio.to_thread(run_all_watches, config, storage, sync_send)


# --------------------------------------------------------------------------- #
# App wiring
# --------------------------------------------------------------------------- #
def build_application(config: Config) -> Application:
    application = Application.builder().token(config.telegram_token).build()
    application.bot_data["config"] = config
    application.bot_data["storage"] = Storage(config.database_path)

    conv = ConversationHandler(
        entry_points=[
            CommandHandler("search", start_search),
            CommandHandler("watch", start_watch),
        ],
        states={
            ORIGIN: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_origin)],
            DESTINATION: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_destination)],
            TRIP_TYPE: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_trip_type)],
            DEPART_DATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_depart_date)],
            RETURN_DATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_return_date)],
            SEAT_CLASS: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_seat_class)],
            STOPS: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_stops)],
            MULTI_AIRLINE: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_multi_airline)],
            AIRLINES: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_airlines)],
            MAX_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_max_price)],
            MIN_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_min_price)],
            EMAIL: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_email)],
        },
        fallbacks=[CommandHandler("cancel", cmd_cancel)],
    )

    application.add_handler(CommandHandler("start", cmd_start))
    application.add_handler(CommandHandler("help", cmd_help))
    application.add_handler(CommandHandler("watches", cmd_watches))
    application.add_handler(CommandHandler("delwatch", cmd_delwatch))
    application.add_handler(conv)

    # Schedule recurring watch checks.
    if application.job_queue is not None:
        interval = max(config.watch_interval_minutes, 1) * 60
        application.job_queue.run_repeating(_watch_job, interval=interval, first=interval)

    return application
