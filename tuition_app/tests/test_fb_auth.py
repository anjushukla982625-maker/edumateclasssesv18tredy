"""Offline tests for the Firebase login layer. The network is replaced with fakes."""
import unittest
from unittest import mock

import requests

from services import auth as fb_auth, fb_firestore


class FakeResponse:
    def __init__(self, status, body=None):
        self.status_code = status
        self._body = body or {}

    def json(self):
        return self._body


def ok(body=None):
    return FakeResponse(200, body)


def err(message):
    return FakeResponse(400, {"error": {"message": message}})


STUDENT_DOC = {"fields": {
    "role": {"stringValue": "student"},
    "full_name": {"stringValue": "Asha"},
    "institution": {"stringValue": "tuition"},
    "class_name": {"stringValue": "Class 10"},
    "disabled": {"booleanValue": False},
}}


class FirestoreConversion(unittest.TestCase):
    def test_round_trip(self):
        data = {"name": "Asha", "age": 15, "ok": True, "note": None, "tags": ["a", "b"],
                "meta": {"x": 1.5}}
        doc = fb_firestore.to_fields(data)
        self.assertEqual(fb_firestore.from_document(doc), data)

    def test_missing_document_is_none(self):
        self.assertIsNone(fb_firestore.from_document({}))


class Login(unittest.TestCase):
    def _login_with(self, lookup_body, profile_response):
        sign_in = ok({"localId": "u1", "idToken": "id-1", "refreshToken": "ref-1", "expiresIn": "3600"})
        with mock.patch("requests.post") as post, mock.patch("requests.request") as req:
            post.side_effect = [sign_in, ok(lookup_body)]
            req.side_effect = [profile_response, FakeResponse(200, {})]
            return fb_auth.login("a@b.com", "secret1"), post, req

    def test_verified_student_gets_a_session(self):
        session, _, _ = self._login_with({"users": [{"emailVerified": True}]},
                                         FakeResponse(200, STUDENT_DOC))
        self.assertEqual(session["token"], "id-1")
        self.assertEqual(session["uid"], "u1")
        self.assertEqual(session["role"], "student")
        self.assertEqual(session["institution"], "tuition")
        self.assertEqual(session["class_name"], "Class 10")

    def test_unverified_email_is_refused(self):
        with self.assertRaises(fb_auth.AuthError) as cm:
            self._login_with({"users": [{"emailVerified": False}]}, FakeResponse(200, STUDENT_DOC))
        self.assertIn("verify your email", str(cm.exception))

    def test_removed_account_is_refused(self):
        doc = {"fields": {"role": {"stringValue": "student"}, "disabled": {"booleanValue": True}}}
        with self.assertRaises(fb_auth.AuthError) as cm:
            self._login_with({"users": [{"emailVerified": True}]}, FakeResponse(200, doc))
        self.assertIn("removed", str(cm.exception))

    def test_missing_profile_is_refused(self):
        with self.assertRaises(fb_auth.AuthError) as cm:
            self._login_with({"users": [{"emailVerified": True}]}, FakeResponse(404, {}))
        self.assertIn("No profile", str(cm.exception))

    def test_wrong_password_message(self):
        with mock.patch("requests.post", return_value=err("INVALID_PASSWORD")):
            with self.assertRaises(fb_auth.AuthError) as cm:
                fb_auth.login("a@b.com", "wrong")
        self.assertEqual(str(cm.exception), "Wrong email or password.")

    def test_no_internet_is_a_network_error(self):
        with mock.patch("requests.post", side_effect=requests.ConnectionError()):
            with self.assertRaises(fb_auth.NetworkError):
                fb_auth.login("a@b.com", "secret1")

    def test_all_auth_errors_are_value_errors(self):
        # Existing screens catch ValueError, so the new errors must be ValueErrors too.
        self.assertTrue(issubclass(fb_auth.AuthError, ValueError))
        self.assertTrue(issubclass(fb_auth.NetworkError, ValueError))


class SignUp(unittest.TestCase):
    def test_creates_login_sends_link_and_profile(self):
        with mock.patch("requests.post") as post, mock.patch("requests.request") as req:
            post.side_effect = [ok({"localId": "u2", "idToken": "id-2"}), ok({})]
            req.return_value = FakeResponse(200, {})
            self.assertTrue(fb_auth.sign_up("new@b.com", "secret1", "Ravi", "tuition", "Class 9"))
        sent_profile = req.call_args.kwargs["json"]["fields"]
        self.assertEqual(sent_profile["role"]["stringValue"], "student")
        self.assertEqual(sent_profile["institution"]["stringValue"], "tuition")
        self.assertEqual(sent_profile["class_name"]["stringValue"], "Class 9")
        self.assertEqual(post.call_args_list[1].kwargs["json"]["requestType"], "VERIFY_EMAIL")

    def test_college_student_has_no_class(self):
        with mock.patch("requests.post") as post, mock.patch("requests.request") as req:
            post.side_effect = [ok({"localId": "u3", "idToken": "id-3"}), ok({})]
            req.return_value = FakeResponse(200, {})
            fb_auth.sign_up("c@b.com", "secret1", "Meena", "college", "")
        fields = req.call_args.kwargs["json"]["fields"]
        self.assertIsNone(fields["class_name"]["nullValue"])

    def test_cannot_create_a_teacher_through_signup(self):
        with mock.patch("requests.post") as post, mock.patch("requests.request") as req:
            post.side_effect = [ok({"localId": "u4", "idToken": "id-4"}), ok({})]
            req.return_value = FakeResponse(200, {})
            fb_auth.sign_up("t@b.com", "secret1", "Fake Teacher", "tuition", "Class 9")
        self.assertEqual(req.call_args.kwargs["json"]["fields"]["role"]["stringValue"], "student")

    def test_existing_email_message(self):
        with mock.patch("requests.post", return_value=err("EMAIL_EXISTS")):
            with self.assertRaises(fb_auth.AuthError) as cm:
                fb_auth.sign_up("x@b.com", "secret1", "X", "tuition", "Class 9")
        self.assertIn("already exists", str(cm.exception))


class PasswordReset(unittest.TestCase):
    def test_unknown_email_looks_like_success(self):
        # Does not reveal which emails have accounts.
        with mock.patch("requests.post", return_value=err("EMAIL_NOT_FOUND")):
            self.assertTrue(fb_auth.send_password_reset("nobody@b.com"))

    def test_other_errors_are_shown(self):
        with mock.patch("requests.post", return_value=err("TOO_MANY_ATTEMPTS_TRY_LATER")):
            with self.assertRaises(fb_auth.AuthError):
                fb_auth.send_password_reset("a@b.com")


class TokenRefresh(unittest.TestCase):
    def test_refresh_replaces_the_token(self):
        fb_auth._sessions["old"] = {"refresh": "r1", "expires": 0, "uid": "u1"}
        refreshed = FakeResponse(200, {"id_token": "new", "refresh_token": "r2", "expires_in": "3600"})
        with mock.patch("requests.post", return_value=refreshed):
            self.assertEqual(fb_auth.current("old"), "new")
        self.assertEqual(fb_auth._sessions["new"]["refresh"], "r2")

    def test_no_internet_keeps_old_token(self):
        fb_auth._sessions["keep"] = {"refresh": "r1", "expires": 0, "uid": "u1"}
        with mock.patch("requests.post", side_effect=requests.ConnectionError()):
            self.assertEqual(fb_auth.current("keep"), "keep")


if __name__ == "__main__":
    unittest.main()
