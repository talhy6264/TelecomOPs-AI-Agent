
# dashboard/n8n_events.py

import json
import logging
import threading
import urllib.request
import urllib.error
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".local_state"

WEBHOOK_FILE = STATE / "n8n_webhook.url"
TOKEN_FILE = STATE / "n8n_api.token"

logger = logging.getLogger(__name__)


def send_n8n_event(event, count):
    """
    Notify local n8n after accepted incidents
    have been saved.

    This is a notification hint, not a transfer
    of ownership of any incident data.
    """

    try:
        url = WEBHOOK_FILE.read_text(
            encoding="utf-8"
        ).strip()

        token = TOKEN_FILE.read_text(
            encoding="utf-8"
        ).strip()

        parsed = urlparse(url)

        # Local-only integration.
        if (
            parsed.scheme != "http"
            or parsed.hostname not in ("localhost", "127.0.0.1")
            or parsed.port != 5678
            or not parsed.path.startswith("/webhook/")
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Invalid local n8n webhook URL")

        payload = json.dumps({
            "event": event,
            "accepted_incidents": count,
        }).encode("utf-8")

        request = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "X-NOC-Key": token,
            },
            method="POST",
        )

        with urllib.request.urlopen(
            request,
            timeout=4,
        ) as response:
            logger.info(
                "n8n webhook accepted event: HTTP %s",
                response.status,
            )

    except (
        OSError,
        ValueError,
        urllib.error.URLError,
    ) as error:
        logger.warning(
            "n8n webhook notification failed: %s",
            type(error).__name__,
        )


def notify_n8n_async(event, count):
    """
    Do not block the NOC browser while
    the webhook request is delivered.
    """

    if count <= 0:
        return

    thread = threading.Thread(
        target=send_n8n_event,
        args=(event, count),
        daemon=True,
        name="n8n-notification",
    )

    thread.start()
