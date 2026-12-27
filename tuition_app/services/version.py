# services/version.py - asks Supabase for the newest build. If the check fails, the app opens normally.
import requests
from config import SUPABASE_URL, SUPABASE_ANON_KEY, APP_BUILD, APP_PLATFORM


def check_for_update():
    try:
        r = requests.get(
            f"{SUPABASE_URL}/rest/v1/app_versions?platform=eq.{APP_PLATFORM}"
            "&select=latest_build,min_build,latest_version,download_url,message&limit=1",
            headers={"apikey": SUPABASE_ANON_KEY,
                     "Authorization": f"Bearer {SUPABASE_ANON_KEY}"},
            timeout=8,
        )
        rows = r.json() if r.status_code == 200 else []
    except Exception:
        return None
    if not rows:
        return None
    row = rows[0]
    return {
        **row,
        "forced": APP_BUILD < row["min_build"],
        "available": APP_BUILD < row["latest_build"],
    }
