"""Offline tests: the app logs out when the account is deleted or removed, and not otherwise."""
import time
import unittest
from unittest import mock

import requests

from services import auth


class R:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body or {}

    def json(self):
        return self._body


GOOD = R(200, {"users": [{"localId": "u1"}]})
PROFILE = R(200, {"fields": {"disabled": {"booleanValue": False}}})


class CheckSession(unittest.TestCase):
    def setUp(self):
        auth._sessions.clear()
        auth._sessions["t"] = {"refresh": "r", "expires": time.time() + 3600, "uid": "u1"}

    def check(self, lookup, profile=PROFILE):
        with mock.patch("requests.post", side_effect=[lookup]), \
             mock.patch("requests.request", return_value=profile):
            return auth.check_session("t")

    def test_valid_account_stays(self):
        self.assertIsNone(self.check(GOOD))

    def test_deleted_login(self):
        self.assertTrue(self.check(R(400, {"error": {"message": "USER_NOT_FOUND"}})))

    def test_deleted_profile(self):
        self.assertEqual(self.check(GOOD, R(404)), auth.ACCOUNT_REMOVED)

    def test_access_removed(self):
        off = R(200, {"fields": {"disabled": {"booleanValue": True}}})
        self.assertEqual(self.check(GOOD, off), auth.ACCOUNT_REMOVED)

    def test_offline_and_server_errors_do_not_log_out(self):
        self.assertIsNone(self.check(requests.ConnectionError()))
        self.assertIsNone(self.check(R(503)))
        self.assertIsNone(self.check(GOOD, R(500)))

    def test_token_still_found_after_two_refreshes(self):
        for n in ("a", "b"):
            auth._sessions["t"]["expires"] = 0
            new = R(200, {"id_token": n, "refresh_token": "r", "expires_in": "3600"})
            with mock.patch("requests.post", return_value=new):
                self.assertEqual(auth.current("t"), n)
        self.assertEqual(auth.current("t"), "b")


if __name__ == "__main__":
    unittest.main()
