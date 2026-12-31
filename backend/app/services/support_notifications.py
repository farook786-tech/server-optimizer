"""Best-effort, privacy-minimal operator notification for saved tickets."""
from urllib.parse import urlsplit

import httpx

from backend.app.core.config import settings
from backend.app.core.logging import logger


async def notify_support(ticket_id: str, priority: str) -> str:
    url = settings.SUPPORT_SLACK_WEBHOOK_URL
    if not url:
        return "NOT_CONFIGURED"
    try:
        parsed = urlsplit(url)
        # Fixed provider, TLS, no redirects or customer-controlled destination.
        if (parsed.scheme != "https" or parsed.hostname != "hooks.slack.com"
                or parsed.port not in (None, 443) or parsed.username or parsed.password
                or parsed.query or parsed.fragment or not parsed.path.startswith("/services/")):
            raise ValueError("Invalid support webhook configuration")
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=False, trust_env=False) as client:
            response = await client.post(url, json={"text": (
                f"InfraMind support ticket {ticket_id} ({priority}). "
                "Review it in the authorized support inbox."
            )})
            response.raise_for_status()
            if response.text.strip() != "ok":
                raise ValueError("Unexpected Slack response")
        return "DELIVERED"
    except Exception as exc:
        logger.warning("Support notification failed (%s)", type(exc).__name__)
        return "FAILED"
