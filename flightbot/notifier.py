"""Email notifications via SMTP."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from typing import List

from .config import EmailConfig
from .models import Flight, SearchParams

logger = logging.getLogger(__name__)


def _build_body(params: SearchParams, flights: List[Flight]) -> str:
    lines = [
        "New flight matches for your search:",
        "",
        params.human_summary(),
        "",
        "-" * 40,
        "",
    ]
    for flight in flights:
        lines.append(flight.human_line())
        lines.append("")
    lines.append("-" * 40)
    lines.append("Sent by your Flight Webscrapper bot.")
    return "\n".join(lines)


def send_email(
    email_cfg: EmailConfig,
    to_address: str,
    subject: str,
    body: str,
) -> None:
    """Send a plain-text email. Raises on failure."""
    if not email_cfg.is_configured:
        raise RuntimeError("Email is not configured (check SMTP_* env vars).")

    msg = EmailMessage()
    msg["From"] = email_cfg.sender
    msg["To"] = to_address
    msg["Subject"] = subject
    msg.set_content(body)

    if email_cfg.use_ssl:
        with smtplib.SMTP_SSL(email_cfg.host, email_cfg.port, timeout=30) as server:
            server.login(email_cfg.user, email_cfg.password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(email_cfg.host, email_cfg.port, timeout=30) as server:
            server.starttls()
            server.login(email_cfg.user, email_cfg.password)
            server.send_message(msg)
    logger.info("Sent flight alert email to %s", to_address)


def notify_flights(
    email_cfg: EmailConfig,
    to_address: str,
    params: SearchParams,
    flights: List[Flight],
) -> None:
    """Compose and send a flight-alert email."""
    cheapest = min((f.price for f in flights if f.price > 0), default=0)
    subject = (
        f"✈️ Flight alert: {params.origin}→{params.destination} "
        f"from ${cheapest:.0f}" if cheapest else
        f"✈️ Flight alert: {params.origin}→{params.destination}"
    )
    send_email(email_cfg, to_address, subject, _build_body(params, flights))
