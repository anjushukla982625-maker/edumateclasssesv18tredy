# services/api.py - server actions. Storage actions go to the storage function (Supabase connects to Backblaze).
# Test actions are not moved to the new system yet, so they show a clear message instead.
import requests
from config import STORAGE_URL, SUPABASE_ANON_KEY
from services.auth import current
from services import db


class ApiError(Exception):
    """A message that is safe to show the user."""


STORAGE_ACTIONS = {"upload-url", "confirm-upload", "delete-file", "check-files", "check-storage"}
TEST_ACTIONS = {"create-test", "add-test-question", "publish-test", "list-tests", "start-test",
                "submit-test-set", "log-exit", "list-test-questions", "delete-test-question",
                "list-test-answers", "mark-test-answer", "delete-test", "archive-test"}
TESTS_URL = STORAGE_URL.rsplit("/", 1)[0] + "/tests"
NOT_MOVED_YET = "This is not available yet."


def call(action, token, timeout=60, **payload):
    if action not in STORAGE_ACTIONS | TEST_ACTIONS:
        raise ApiError(NOT_MOVED_YET)
    try:
        r = requests.post(
            TESTS_URL if action in TEST_ACTIONS else STORAGE_URL,
            headers={"apikey": SUPABASE_ANON_KEY,
                     "Authorization": f"Bearer {current(token)}",
                     "Content-Type": "application/json"},
            json={"action": action, **payload},
            timeout=timeout,
        )
    except requests.RequestException:
        db.failed = True
        raise ApiError("No internet connection. Check your connection and try again.")
    if r.status_code != 200:
        try:
            message = r.json().get("error")
        except ValueError:
            message = None
        raise ApiError(message or f"Error {r.status_code}")
    return r.json()


def add_question(*args, **kwargs):
    raise ApiError(NOT_MOVED_YET)


def review_answer(*args, **kwargs):
    raise ApiError(NOT_MOVED_YET)


def list_questions(*args, **kwargs):
    raise ApiError(NOT_MOVED_YET)


def delete_question(*args, **kwargs):
    raise ApiError(NOT_MOVED_YET)


def submit_test(*args, **kwargs):
    raise ApiError(NOT_MOVED_YET)
