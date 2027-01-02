"""Firestore data access with the same functions as the old services/db.py.

Query strings keep the old format (select=..., order=field.desc, limit=N, field=eq.X, field=in.(A,B)),
so the screens do not change. Equal-value filters run in Firestore; the rest runs in Python,
which needs no composite indexes to be set up by hand.
"""
import re
import time

import requests

from services.firebase_config import FIRESTORE_URL
from services.fb_firestore import to_fields, from_document, to_value
from services import auth

CACHED = ("notices",)    # read-only essentials kept for offline use
store = None                        # main.py sets this to page.client_storage
failed = False                      # True after a request could not reach the server
TIMEOUT = 15


class Offline(requests.ConnectionError):
    pass


def _send(method, url, **kwargs):
    global failed
    try:
        return method(url, **kwargs)
    except (requests.ConnectionError, requests.Timeout):
        failed = True
        raise Offline("No internet connection. Check your network and try again.")


def _headers(token):
    if not token:
        return {}
    return {"Authorization": f"Bearer {auth.current(token)}"}


def saved(table):
    return (store.get(f"cache.last.{table}") if store is not None else None) or []


def clear_cache():
    if store is not None:
        for key in store.get_keys("cache."):
            store.remove(key)


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _parse(query):
    """Returns (filters, order, limit). filters is a list of (field, 'eq'|'in', [values])."""
    filters, order, limit = [], None, None
    for part in (query or "").split("&"):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        if key == "select":
            continue
        if key == "order":
            field, _, direction = value.partition(".")
            order = (field, direction == "desc")
        elif key == "limit":
            limit = int(value)
        elif value.startswith("eq."):
            filters.append((key, "eq", [value[3:]]))
        elif value.startswith("in."):
            items = value[3:].strip("()")
            filters.append((key, "in", [i.strip().strip('"') for i in items.split(",") if i.strip()]))
    return filters, order, limit


def _doc_id(name):
    return name.rsplit("/", 1)[-1]


def _row(doc):
    data = from_document(doc) or {}
    data["id"] = _doc_id(doc["name"])
    return data


def _get_doc(table, doc_id, token):
    r = _send(requests.get, f"{FIRESTORE_URL}/{table}/{doc_id}", headers=_headers(token), timeout=TIMEOUT)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return _row(r.json())


def _run_query(table, equal, limit, token):
    where = [{"fieldFilter": {"field": {"fieldPath": k}, "op": "EQUAL", "value": to_value(v)}}
             for k, v in equal]
    structured = {"from": [{"collectionId": table}]}
    if len(where) == 1:
        structured["where"] = where[0]
    elif where:
        structured["where"] = {"compositeFilter": {"op": "AND", "filters": where}}
    if limit:
        structured["limit"] = limit
    r = _send(requests.post, f"{FIRESTORE_URL}:runQuery",
              headers=_headers(token), json={"structuredQuery": structured}, timeout=TIMEOUT)
    r.raise_for_status()
    return [_row(item["document"]) for item in r.json() if "document" in item]


def _matches(row, field, op, values):
    if op == "eq":
        return str(row.get(field)) == values[0]
    return str(row.get(field)) in values


def select(table, query="", token=None):
    key = f"cache.{table}.{query}"
    try:
        rows = _read(table, query, token)
    except Offline:
        if table in CACHED and store is not None and store.contains_key(key):
            return store.get(key)
        raise
    if table in CACHED and store is not None:
        try:
            store.set(key, rows)
            store.set(f"cache.last.{table}", rows)
        except Exception:
            pass            # caching is optional
    return rows


def _read(table, query, token):
    filters, order, limit = _parse(query)
    id_eq = [vals[0] for f, op, vals in filters if f == "id" and op == "eq"]
    id_in = [vals for f, op, vals in filters if f == "id" and op == "in"]
    other = [(f, op, vals) for f, op, vals in filters if f != "id"]
    equal = [(f, vals[0]) for f, op, vals in other if op == "eq"]

    if id_eq:
        rows = [d for d in (_get_doc(table, i, token) for i in id_eq) if d]
    elif id_in:
        rows = [d for d in (_get_doc(table, i, token) for i in id_in[0][:30]) if d]
    else:
        # A limit can go to Firestore only if nothing else reorders or filters the rows.
        server_limit = limit if not order and not any(op == "in" for _, op, _ in other) else None
        rows = _run_query(table, equal, server_limit, token)

    for f, op, vals in other:
        rows = [r for r in rows if _matches(r, f, op, vals)]
    if order:
        field, desc = order
        rows.sort(key=lambda r: _sort_key(r.get(field)), reverse=desc)
    if limit:
        rows = rows[:limit]
    return rows


def _sort_key(value):
    return (value is None, value if isinstance(value, (int, float)) else str(value or ""))


def insert(table, row, token):
    data = dict(row)
    data.setdefault("created_at", _now())
    r = _send(requests.post, f"{FIRESTORE_URL}/{table}", headers=_headers(token),
              json=to_fields(data), timeout=TIMEOUT)
    r.raise_for_status()
    return [_row(r.json())]


def update(table, match, row, token):
    """match example: 'id=eq.1'. Only the fields in row change.
    With an id, the document is written directly, and created if it does not exist yet (used for app settings)."""
    m = re.fullmatch(r"id=eq\.([^&]+)", match or "")
    if m:
        params = [("updateMask.fieldPaths", k) for k in row]
        r = _send(requests.patch, f"{FIRESTORE_URL}/{table}/{m.group(1)}", params=params,
                  headers=_headers(token), json=to_fields(row), timeout=TIMEOUT)
        r.raise_for_status()
        return [_row(r.json())]
    ids = _ids_for(table, match, token)
    updated = []
    for doc_id in ids:
        params = [("updateMask.fieldPaths", k) for k in row]
        r = _send(requests.patch, f"{FIRESTORE_URL}/{table}/{doc_id}", params=params,
                  headers=_headers(token), json=to_fields(row), timeout=TIMEOUT)
        r.raise_for_status()
        updated.append(_row(r.json()))
    return updated


def delete(table, match, token):
    """match example: 'id=eq.5'"""
    rows = select(table, match, token)
    for row in rows:
        r = _send(requests.delete, f"{FIRESTORE_URL}/{table}/{row['id']}",
                  headers=_headers(token), timeout=TIMEOUT)
        r.raise_for_status()
    return rows


def _ids_for(table, match, token):
    return [row["id"] for row in select(table, match, token)]
