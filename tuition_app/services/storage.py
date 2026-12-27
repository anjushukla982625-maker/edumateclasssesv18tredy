# services/storage.py - uploads, deletes, checks and download links. The server does the work.
import requests
from config import SUPABASE_URL, SUPABASE_ANON_KEY
from services.api import call, ApiError
from services.auth import current

_session = {"token": None}


def set_token(token):
    """Call with the token on login, and with None on logout."""
    _session["token"] = token


def _token():
    if not _session["token"]:
        raise ApiError("Please log in again.")
    return _session["token"]


def _upload(local_path, slot_args, confirm_args):
    token = _token()
    slot = call("upload-url", token, **slot_args)
    with open(local_path, "rb") as f:
        r = requests.put(slot["url"], data=f,
                         headers={"Content-Type": slot["contentType"]}, timeout=900)
    if r.status_code not in (200, 201):
        raise ApiError(f"Upload failed ({r.status_code}). Check your connection and try again.")
    call("confirm-upload", token, timeout=120, key=slot["key"], **confirm_args)
    return slot["key"]


def upload_material(local_path, folder, filename, kind, title, subject=None):
    """kind is 'pdf' or 'video'. Teachers only."""
    return _upload(local_path,
                   {"kind": kind, "folder": folder, "filename": filename},
                   {"kind": kind, "title": title, "subject": subject})


def upload_avatar(local_path, filename):
    """filename is '<user id>.<ext>'. Returns the stored key."""
    return _upload(local_path, {"kind": "avatar", "filename": filename}, {"kind": "avatar"})


def delete_material(table, row_id):
    """table is 'pdfs' or 'videos'. Teachers only."""
    call("delete-file", _token(), table=table, id=row_id)


def files_exist(keys):
    return call("check-files", _token(), keys=list(keys))["exists"]


def file_exists(key_name):
    try:
        return bool(files_exist([key_name]).get(key_name))
    except Exception:
        return False


def check_connection():
    try:
        r = call("check-storage", _token())
        return r["connected"], r["message"]
    except Exception as ex:
        return False, str(ex)[:150]


def get_download_link(key_name):
    """Returns a link that works for 1 hour. The server counts the download."""
    r = requests.post(
        f"{SUPABASE_URL}/functions/v1/sign-link",
        headers={"apikey": SUPABASE_ANON_KEY,
                 "Authorization": f"Bearer {current(_token())}",
                 "Content-Type": "application/json"},
        json={"key": key_name},
        timeout=20,
    )
    if r.status_code != 200:
        raise ApiError(f"Could not get the link ({r.status_code}): {r.text[:150]}")
    return r.json()["url"]


def upload_logo(local_path, ext):
    """Driver only. ext is png, jpg or jpeg. Returns the stored key."""
    return _upload(local_path, {"kind": "logo", "filename": f"logo.{ext}"}, {"kind": "logo"})


def public_link(key_name):
    """Link for the public school logo. Works before login."""
    r = requests.post(
        f"{SUPABASE_URL}/functions/v1/sign-link",
        headers={"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"},
        json={"key": key_name},
        timeout=20,
    )
    if r.status_code != 200:
        raise ApiError(f"Could not get the logo ({r.status_code})")
    return r.json()["url"]
