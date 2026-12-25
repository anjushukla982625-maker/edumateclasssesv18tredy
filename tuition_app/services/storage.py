# services/storage.py - uploads, checks and deletes use the B2 key. Download links come from
# the Supabase function "sign-link", so the key is not needed for downloads.
import boto3
import requests
from botocore.config import Config
from config import (B2_BUCKET, B2_ENDPOINT, B2_KEY_ID, B2_APP_KEY,
                    SUPABASE_URL, SUPABASE_ANON_KEY)

_s3 = boto3.client(
    "s3",
    endpoint_url=B2_ENDPOINT,
    aws_access_key_id=B2_KEY_ID,
    aws_secret_access_key=B2_APP_KEY,
    config=Config(
        signature_version="s3v4",
        s3={"addressing_style": "path"},
        request_checksum_calculation="when_required",
        response_checksum_validation="when_required",
        retries={"max_attempts": 5, "mode": "standard"},
        connect_timeout=30,
        read_timeout=120,
    ),
)

_CONTENT_TYPES = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "mp4": "video/mp4",
    "m4v": "video/mp4",
    "mov": "video/quicktime",
    "webm": "video/webm",
}

_session = {"token": None}


def set_token(token):
    """Called after login so download links are made for the logged-in user."""
    _session["token"] = token


def upload_pdf(local_path, key_name):
    ext = key_name.rsplit(".", 1)[-1].lower()
    _s3.upload_file(local_path, B2_BUCKET, key_name,
                    ExtraArgs={"ContentType": _CONTENT_TYPES.get(ext, "application/octet-stream")})
    return key_name


def upload_file(local_path, key_name):
    return upload_pdf(local_path, key_name)


def file_exists(key_name):
    try:
        _s3.head_object(Bucket=B2_BUCKET, Key=key_name)
        return True
    except Exception:
        return False


def delete_file(key_name):
    _s3.delete_object(Bucket=B2_BUCKET, Key=key_name)


def check_connection():
    try:
        _s3.list_objects_v2(Bucket=B2_BUCKET, MaxKeys=1)
        return True, "Connected to storage"
    except Exception as ex:
        return False, str(ex)[:150]


def get_download_link(key_name):
    """Asks the Supabase function for a one-hour link. Raises an error if it fails."""
    token = _session["token"] or SUPABASE_ANON_KEY
    r = requests.post(
        f"{SUPABASE_URL}/functions/v1/sign-link",
        headers={"apikey": SUPABASE_ANON_KEY,
                 "Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"},
        json={"key": key_name},
        timeout=20,
    )
    if r.status_code != 200:
        raise RuntimeError(f"Could not get the link ({r.status_code}): {r.text[:150]}")
    return r.json()["url"]