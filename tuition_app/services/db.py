# services/db.py - read and write Supabase tables through the REST API.
# Row Level Security (supabase_setup.sql) decides what each user may read or write.
import requests
from config import SUPABASE_URL
from services.auth import auth_headers


CACHED = ("notices", "subjects")   # read-only essentials kept for offline use
store = None                        # main.py sets this to page.client_storage
failed = False                      # True after a request could not reach the server


class Offline(requests.ConnectionError):
    pass


def _send(method, url, **kwargs):
    global failed
    try:
        return method(url, **kwargs)
    except (requests.ConnectionError, requests.Timeout):
        failed = True
        raise Offline("No internet connection. Check your network and try again.")


def saved(table):
    return (store.get(f"cache.last.{table}") if store is not None else None) or []


def clear_cache():
    if store is not None:
        for key in store.get_keys("cache."):
            store.remove(key)


def select(table, query="", token=None):
    key = f"cache.{table}.{query}"
    try:
        r = _send(requests.get, f"{SUPABASE_URL}/rest/v1/{table}?{query}",
                  headers=auth_headers(token), timeout=15)
    except Offline:
        if table in CACHED and store is not None and store.contains_key(key):
            return store.get(key)
        raise
    r.raise_for_status()
    rows = r.json()
    if table in CACHED and store is not None:
        try:
            store.set(key, rows)
            store.set(f"cache.last.{table}", rows)
        except Exception:
            pass            # caching is optional
    return rows


def insert(table, row, token):
    headers = {**auth_headers(token), "Prefer": "return=representation"}
    r = _send(requests.post, f"{SUPABASE_URL}/rest/v1/{table}",
                      headers=headers, json=row, timeout=15)
    r.raise_for_status()
    return r.json()


def update(table, match, row, token):
    """match example: 'id=eq.1'"""
    headers = {**auth_headers(token), "Prefer": "return=representation"}
    r = _send(requests.patch, f"{SUPABASE_URL}/rest/v1/{table}?{match}",
                       headers=headers, json=row, timeout=15)
    r.raise_for_status()
    return r.json()


def delete(table, match, token):
    """match example: 'id=eq.5'"""
    r = _send(requests.delete, f"{SUPABASE_URL}/rest/v1/{table}?{match}",
                        headers={**auth_headers(token), "Prefer": "return=representation"}, timeout=15)
    r.raise_for_status()
    return r.json()
