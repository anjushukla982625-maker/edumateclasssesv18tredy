# services/api.py - every privileged action goes through the Supabase "api" function.
import requests
from config import SUPABASE_URL, SUPABASE_ANON_KEY
from services.auth import current
from services import db


class ApiError(Exception):
    """A message that is safe to show the user."""


def call(action, token, timeout=60, **payload):
    try:
        r = requests.post(
            f"{SUPABASE_URL}/functions/v1/api",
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
        raise ApiError(r.text[:200] or f"Error {r.status_code}")
    return r.json()


def submit_test(token, attempt_id, answers, question_ids=None):
    """Safe to call again with the same attempt_id if the first call failed."""
    return call("submit-test", token, attempt_id=attempt_id, answers=answers,
                question_ids=question_ids)


def add_question(token, question, question_type, answer=None, answer_text=None,
                 option_a=None, option_b=None, option_c=None, option_d=None, question_id=None):
    return call("add-question", token, question=question, question_type=question_type,
                answer=answer, answer_text=answer_text, option_a=option_a,
                option_b=option_b, option_c=option_c, option_d=option_d, id=question_id)


def review_answer(token, answer_id, correct):
    return call("review-answer", token, answer_id=answer_id, correct=correct)


def list_questions(token):
    return call("list-questions", token)["questions"]


def delete_question(token, question_id):
    return call("delete-question", token, id=question_id)
