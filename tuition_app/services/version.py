# services/version.py - reads the newest build from Firestore (app_versions/android).
# If the check fails, the app opens normally.
import requests
from config import APP_BUILD
from services.firebase_config import FIRESTORE_URL
from services.fb_firestore import from_document


def check_for_update():
    try:
        r = requests.get(f"{FIRESTORE_URL}/app_versions/android", timeout=8)
        row = from_document(r.json()) if r.status_code == 200 else None
    except Exception:
        return None
    if not row or "min_build" not in row or "latest_build" not in row:
        return None
    return {
        **row,
        "forced": APP_BUILD < row["min_build"],
        "available": APP_BUILD < row["latest_build"],
    }
