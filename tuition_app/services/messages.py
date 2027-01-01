# services/messages.py - turns technical errors into plain sentences for users.
import re

import requests

from services.api import ApiError

GENERIC = "Something went wrong. Please try again."
OFFLINE = "No internet connection. Check your connection and try again."


def friendly(ex):
    """Returns a sentence a teacher or student can understand. Technical details go to the console only."""
    if isinstance(ex, (requests.ConnectionError, requests.Timeout)):
        return OFFLINE
    if isinstance(ex, ApiError):
        text = str(ex).strip()
        if not text or "internal server" in text.lower() or text.startswith(("{", "<")):
            return GENERIC
        # Drop codes such as "(403):" and keep the readable part after them.
        if re.search(r"\(\d{3}\)", text) and ": " in text:
            text = text.split(": ", 1)[1].strip()
        return text if text else GENERIC
    return GENERIC
