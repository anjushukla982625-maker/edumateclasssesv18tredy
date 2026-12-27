# services/db.py - read and write Supabase tables through the REST API.
# Row Level Security (supabase_setup.sql) decides what each user may read or write.
import requests
from config import SUPABASE_URL
from services.auth import auth_headers


def select(table, query="", token=None):
    r = requests.get(f"{SUPABASE_URL}/rest/v1/{table}?{query}",
                     headers=auth_headers(token), timeout=15)
    r.raise_for_status()
    return r.json()


def insert(table, row, token):
    headers = {**auth_headers(token), "Prefer": "return=representation"}
    r = requests.post(f"{SUPABASE_URL}/rest/v1/{table}",
                      headers=headers, json=row, timeout=15)
    r.raise_for_status()
    return r.json()


def update(table, match, row, token):
    """match example: 'id=eq.1'"""
    headers = {**auth_headers(token), "Prefer": "return=representation"}
    r = requests.patch(f"{SUPABASE_URL}/rest/v1/{table}?{match}",
                       headers=headers, json=row, timeout=15)
    r.raise_for_status()
    return r.json()


def delete(table, match, token):
    """match example: 'id=eq.5'"""
    r = requests.delete(f"{SUPABASE_URL}/rest/v1/{table}?{match}",
                        headers={**auth_headers(token), "Prefer": "return=representation"}, timeout=15)
    r.raise_for_status()
    return r.json()
