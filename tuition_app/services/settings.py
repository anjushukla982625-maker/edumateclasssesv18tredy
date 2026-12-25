# services/settings.py - app name and logo, stored in Supabase (table app_settings).
# Anyone can read these. Only drivers can change them (see supabase_setup.sql).
from services import db, storage

DEFAULT_NAME = "Tuition App"
LOGO_PREFIX = "branding/logo"


def get_settings():
    """Returns {'app_name': str, 'logo_url': str or None}. Never raises."""
    name, logo_url = DEFAULT_NAME, None
    try:
        rows = db.select("app_settings", "select=app_name,logo_key&id=eq.1")
        if rows:
            name = rows[0].get("app_name") or DEFAULT_NAME
            if rows[0].get("logo_key"):
                logo_url = storage.get_download_link(rows[0]["logo_key"])
    except Exception:
        pass
    return {"app_name": name, "logo_url": logo_url}


def save_settings(token, app_name, logo_path=None, ext=None):
    """Driver only. Optionally uploads a new logo (ext = png, jpg or jpeg)."""
    row = {"app_name": app_name}
    if logo_path and ext:
        key = f"{LOGO_PREFIX}.{ext}"
        storage.upload_file(logo_path, key)
        row["logo_key"] = key
    db.update("app_settings", "id=eq.1", row, token)
