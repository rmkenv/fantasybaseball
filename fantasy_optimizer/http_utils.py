"""HTTP utilities with retry/backoff."""

from __future__ import annotations

import time
import logging
from typing import Any, Optional

import requests

logger = logging.getLogger(__name__)


def get_with_retry(
    session: requests.Session,
    url: str,
    params: Optional[dict] = None,
    headers: Optional[dict] = None,
    timeout: int = 20,
    retries: int = 3,
    backoff: float = 1.5,
) -> requests.Response:
    """GET with exponential backoff. Re-raises last exception after exhausting retries."""
    last_exc: Optional[Exception] = None
    for attempt in range(retries):
        try:
            resp = session.get(url, params=params, headers=headers, timeout=timeout)
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            last_exc = exc
            sleep_time = backoff ** attempt
            logger.warning(
                "Request failed (attempt %d/%d): %s — retrying in %.1fs",
                attempt + 1,
                retries,
                exc,
                sleep_time,
            )
            if attempt < retries - 1:
                time.sleep(sleep_time)
    raise last_exc  # type: ignore[misc]
