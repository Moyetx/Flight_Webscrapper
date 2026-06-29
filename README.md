# ✈️ Flight Webscrapper

A chat bot that **scrapes real flights** (via Google Flights) and lets you
filter them by the parameters you actually care about — then watches routes
for you and sends alerts over **Telegram** and **email**.

You talk to it in a Telegram chat. It asks a few questions, scrapes matching
flights, and shows the cheapest results. You can also save a search as a
**watch** — the bot re-checks it on a schedule and pings you (Telegram + email)
when good matches appear or prices drop.

## Features

Choose from all of these parameters in chat:

| Parameter | What it does |
|-----------|--------------|
| **Origin / Destination** | Airports by IATA code (e.g. `JFK`, `LAX`). |
| **Trip type** | One-way or round-trip. |
| **Departure & return dates** | Any date; accepts `YYYY-MM-DD`, `DD/MM/YYYY`, `July 15 2026`, etc. |
| **Cabin class** | Economy, premium economy, business, first. |
| **Stops** | Any / nonstop (direct) only / only flights with layovers. |
| **Multiple airlines** | Allow or reject combined multi-airline itineraries. |
| **Airlines** | Restrict to specific airlines (e.g. `Delta, United`). |
| **Price range** | Minimum and/or maximum price filter. |
| **Passengers** | Number of adults / children. |

Plus:

- 🔔 **Recurring watches** — saved searches re-checked on a schedule.
- 📨 **Email alerts** via SMTP (Gmail App Passwords supported).
- 💬 **Telegram alerts** straight into your chat.
- 🖥 **CLI mode** to search without Telegram (`cli.py`).

## Architecture

```
main.py            → starts the Telegram bot (long-polling)
cli.py             → command-line search (no Telegram needed)
flightbot/
├── config.py      → loads settings from .env
├── models.py      → SearchParams + Flight data models
├── scraper.py     → wraps fast-flights (scrapes Google Flights)
├── filters.py     → applies airline/stops/price filters + sorting
├── notifier.py    → SMTP email alerts
├── storage.py     → SQLite persistence for saved watches
├── watcher.py     → re-runs watches and decides when to alert
└── bot.py         → Telegram conversation + scheduled job wiring
tests/             → unit tests (filters, models, storage — no network)
```

## Setup

1. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

2. **Create a Telegram bot**

   Open Telegram, message [@BotFather](https://t.me/BotFather), send
   `/newbot`, and copy the token it gives you.

3. **Configure environment**

   ```bash
   cp .env.example .env
   # edit .env and set TELEGRAM_BOT_TOKEN (and SMTP_* if you want email alerts)
   ```

4. **Run the bot**

   ```bash
   python main.py
   ```

   Then open your bot in Telegram and send `/start`.

## Using the bot

| Command | Description |
|---------|-------------|
| `/start`, `/help` | Show the welcome / help message. |
| `/search` | Walk through the parameters and search flights now. |
| `/watch` | Same flow, but saves a recurring watch with alerts. |
| `/watches` | List your saved watches. |
| `/delwatch <id>` | Delete a watch. |
| `/cancel` | Abort the current step. |

The bot asks one question at a time and offers quick-reply buttons for
choices. For optional fields (airlines, price), just type `skip`.

## Command-line usage

Try the scraper without setting up Telegram:

```bash
python cli.py --from JFK --to LAX --date 2026-07-20 \
    --max-price 600 --stops nonstop --airlines "Delta,United"
```

## Email alerts

Set the `SMTP_*` variables in `.env`. For Gmail:

1. Enable 2-Step Verification on your Google account.
2. Create an **App Password** at <https://myaccount.google.com/apppasswords>.
3. Use that 16-character password as `SMTP_PASSWORD`.

When you create a watch with `/watch`, the bot asks for an email address
(optional). Matching flights are then emailed to you in addition to the
Telegram alert.

## How scraping works (and a note on networks)

Scraping is handled by the [`fast-flights`](https://pypi.org/project/fast-flights/)
library, which queries Google Flights. This requires **outbound network access
to `google.com`**. Some hosting/sandbox environments block this with an egress
policy — in that case the bot returns a friendly "could not fetch flights"
message. Run it from a machine or server with open internet access and it works
out of the box.

If your network blocks the default fast client, set `SCRAPER_FETCH_MODE=fallback`
(the default) or `force-fallback` in `.env` to use the Playwright-based fetch.

## WhatsApp instead of Telegram?

This project ships with **Telegram** because it's free and needs no business
verification. The bot logic is cleanly separated from the messaging layer
(`bot.py` is the only Telegram-specific file), so it can be adapted to WhatsApp
via the [WhatsApp Cloud API](https://developers.facebook.com/docs/whatsapp) or a
provider like Twilio: reuse `scraper.py`, `filters.py`, `notifier.py`,
`storage.py`, and `watcher.py`, and replace `bot.py` with a WhatsApp webhook
handler that drives the same conversation states.

## Running the tests

```bash
python -m unittest discover -s tests -v
```

The tests cover filtering, sorting, parameter serialization, and watch
storage — none require network access.

## Disclaimer

This tool scrapes publicly visible flight data for personal use. Respect the
terms of service of any data source and avoid aggressive request rates. Prices
shown are best-effort and should be confirmed with the airline before booking.
