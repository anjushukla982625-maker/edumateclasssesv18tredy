#!/usr/bin/env python3
"""
READ-ONLY check: compares the files in your Backblaze bucket with the database.
It changes and deletes NOTHING.

Run it on YOUR computer, never inside the app and never share its output with anyone.

Setup (once):
    pip install boto3 requests

Run (Linux/Mac):
    export B2_KEY_ID=...  B2_APP_KEY=...  B2_BUCKET=tution-pd \
           B2_ENDPOINT=https://s3.us-east-005.backblazeb2.com \
           SUPABASE_URL=https://dgwlsvdcdtvivjvubzss.supabase.co \
           SUPABASE_SERVICE_ROLE_KEY=...
    python3 tools/reconcile_storage.py

Windows (PowerShell): use   $env:B2_KEY_ID="..."   before the same command.
The service role key is in Supabase > Project Settings > API. It is very powerful: keep it secret.
"""
import os
import sys

import boto3
import requests
from botocore.config import Config


def env(name):
    value = os.environ.get(name)
    if not value:
        sys.exit(f"Missing environment variable: {name}")
    return value


def bucket_keys(s3, bucket):
    keys, token = set(), None
    while True:
        kwargs = {"Bucket": bucket, "MaxKeys": 1000}
        if token:
            kwargs["ContinuationToken"] = token
        page = s3.list_objects_v2(**kwargs)
        keys.update(item["Key"] for item in page.get("Contents", []))
        if not page.get("IsTruncated"):
            return keys
        token = page["NextContinuationToken"]


def db_keys(url, service_key, table, column):
    headers = {"apikey": service_key, "Authorization": f"Bearer {service_key}"}
    keys, offset = set(), 0
    while True:
        r = requests.get(
            f"{url}/rest/v1/{table}?select={column}&order=id&limit=1000&offset={offset}",
            headers=headers, timeout=30)
        r.raise_for_status()
        rows = r.json()
        keys.update(row[column] for row in rows if row.get(column))
        if len(rows) < 1000:
            return keys
        offset += 1000


def main():
    s3 = boto3.client(
        "s3",
        endpoint_url=env("B2_ENDPOINT"),
        aws_access_key_id=env("B2_KEY_ID"),
        aws_secret_access_key=env("B2_APP_KEY"),
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )
    bucket = env("B2_BUCKET")
    url = env("SUPABASE_URL").rstrip("/")
    service_key = env("SUPABASE_SERVICE_ROLE_KEY")

    files = bucket_keys(s3, bucket)
    used = set()
    used |= db_keys(url, service_key, "pdfs", "b2_key")
    used |= db_keys(url, service_key, "videos", "b2_key")
    used |= db_keys(url, service_key, "profiles", "avatar_key")
    used |= db_keys(url, service_key, "app_settings", "logo_key")

    broken = sorted(used - files)
    orphans = sorted(files - used)

    print(f"Files in bucket:        {len(files)}")
    print(f"Files the app uses:     {len(used)}")
    print(f"\nBROKEN ({len(broken)}): the app points to these, but they are NOT in the bucket.")
    print("   Students will see 'missing from storage' for these. Re-upload or remove the record.")
    for key in broken:
        print("   ", key)
    print(f"\nORPHANS ({len(orphans)}): in the bucket, but the app does not use them.")
    print("   Usually old uploads or deleted files. Review before deleting anything.")
    for key in orphans:
        print("   ", key)
    print("\nNothing was changed or deleted.")


if __name__ == "__main__":
    main()
