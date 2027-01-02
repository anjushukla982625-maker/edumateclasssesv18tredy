# services/settings.py - app name and logo (Firestore document app_settings/1).
# Anyone can read these. Only drivers can change them (see firebase/firestore.rules).
from services import db, storage

DEFAULT_NAME = "D2 Learning Hub"


def get_settings():
    """Returns {'app_name': str, 'logo_url': str or None}. Never raises."""
    name, logo_url = DEFAULT_NAME, None
    try:
        rows = db.select("app_settings", "select=app_name,logo_key&id=eq.1")
        if rows:
            name = rows[0].get("app_name") or DEFAULT_NAME
            if rows[0].get("logo_key"):
                logo_url = storage.public_link(rows[0]["logo_key"])
    except Exception:
        pass
    return {"app_name": name, "logo_url": logo_url}


def save_settings(token, app_name, logo_path=None, ext=None):
    """Driver only. Optionally uploads a new logo (ext = png, jpg or jpeg)."""
    row = {"app_name": app_name}
    if logo_path and ext:
        row["logo_key"] = storage.upload_logo(logo_path, ext)
    db.update("app_settings", "id=eq.1", row, token)
