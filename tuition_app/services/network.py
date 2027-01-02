# services/network.py - quick check that the server can be reached.
import requests


def is_online():
    """True if Firebase answers. Any answer counts, even an error, because it means the network works."""
    try:
        requests.get("https://firestore.googleapis.com/", timeout=5)
        return True
    except requests.RequestException:
        return False
