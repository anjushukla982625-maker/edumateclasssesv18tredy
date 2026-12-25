# services/storage.py - upload files, check files, and make temporary download links on Backblaze B2.
import boto3
from botocore.config import Config
from config import (B2_BUCKET, B2_ENDPOINT, B2_KEY_ID, B2_APP_KEY,
                    LINK_EXPIRY_MINUTES)

# Settings for Backblaze B2:
# - path addressing puts the bucket name in the URL path (the form B2 expects)
# - signature v4 is what B2's S3 API uses
# - checksum settings avoid headers that B2 can reject during uploads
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


def upload_pdf(local_path, key_name):
    """key_name is the path inside the bucket, e.g. 'maths/chapter1.pdf'."""
    ext = key_name.rsplit(".", 1)[-1].lower()
    _s3.upload_file(local_path, B2_BUCKET, key_name,
                    ExtraArgs={"ContentType": _CONTENT_TYPES.get(ext, "application/octet-stream")})
    return key_name


def upload_file(local_path, key_name):
    """Same as upload_pdf, for images such as the app logo."""
    return upload_pdf(local_path, key_name)


def file_exists(key_name):
    """True if the file is really in the bucket."""
    try:
        _s3.head_object(Bucket=B2_BUCKET, Key=key_name)
        return True
    except Exception:
        return False


def get_download_link(key_name):
    return _s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": B2_BUCKET, "Key": key_name},
        ExpiresIn=LINK_EXPIRY_MINUTES * 60,
    )


def check_connection():
    """Returns (ok, message). Used by the driver's System check."""
    try:
        _s3.list_objects_v2(Bucket=B2_BUCKET, MaxKeys=1)
        return True, "Connected to storage"
    except Exception as ex:
        return False, str(ex)[:150]


def delete_file(key_name):
    """Removes a file from Backblaze."""
    _s3.delete_object(Bucket=B2_BUCKET, Key=key_name)
