# services/network.py - quick check that the server can be reached.
import requests
from config import SUPABASE_URL


def is_online():
    """True if the server answers. Any answer counts, even an error, because it means the network works."""
    try:
        requests.get(SUPABASE_URL + "/rest/v1/", timeout=5)
        return True
    except requests.RequestException:
        return False
