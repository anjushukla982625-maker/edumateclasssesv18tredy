"""Offline tests for the Firestore data layer. Network calls are replaced with fakes."""
import unittest
from unittest import mock

import requests

from services import db as fb_db


class Resp:
    def __init__(self, status=200, body=None):
        self.status_code = status
        self._body = body

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")


def doc(doc_id, **fields):
    from services.fb_firestore import to_fields
    return {"name": f"projects/p/databases/(default)/documents/notices/{doc_id}", **to_fields(fields)}


def query_result(*docs):
    return Resp(200, [{"document": d} for d in docs] or [{"readTime": "t"}])


class Parsing(unittest.TestCase):
    def test_parses_eq_in_order_limit(self):
        f, o, l = fb_db._parse("select=id,name&role=eq.teacher&id=in.(a,b)&order=month.desc&limit=5")
        self.assertIn(("role", "eq", ["teacher"]), f)
        self.assertIn(("id", "in", ["a", "b"]), f)
        self.assertEqual(o, ("month", True))
        self.assertEqual(l, 5)

    def test_empty_query(self):
        self.assertEqual(fb_db._parse(""), ([], None, None))


class Select(unittest.TestCase):
    def setUp(self):
        self.auth = mock.patch.object(fb_db.auth, "current", side_effect=lambda t: t)
        self.auth.start()

    def tearDown(self):
        self.auth.stop()

    def test_equal_filter_runs_in_firestore(self):
        with mock.patch("requests.post", return_value=query_result(
                doc("n1", role="student"), doc("n2", role="teacher"))) as post:
            rows = fb_db.select("notices", "role=eq.teacher", "tok")
        self.assertEqual([r["id"] for r in rows], ["n2"])
        where = post.call_args.kwargs["json"]["structuredQuery"]["where"]
        self.assertEqual(where["fieldFilter"]["field"]["fieldPath"], "role")

    def test_order_desc_and_limit(self):
        docs = [doc("a", month="2026-01"), doc("b", month="2026-03"), doc("c", month="2026-02")]
        with mock.patch("requests.post", return_value=query_result(*docs)):
            rows = fb_db.select("fees", "order=month.desc&limit=2", "tok")
        self.assertEqual([r["id"] for r in rows], ["b", "c"])

    def test_in_filter_on_a_field(self):
        docs = [doc("a", student_id="s1"), doc("b", student_id="s2"), doc("c", student_id="s3")]
        with mock.patch("requests.post", return_value=query_result(*docs)):
            rows = fb_db.select("x", "student_id=in.(s1,s3)", "tok")
        self.assertEqual([r["id"] for r in rows], ["a", "c"])

    def test_lookup_by_id_reads_one_document(self):
        with mock.patch("requests.get", return_value=Resp(200, doc("uid1", full_name="Asha"))) as get, \
             mock.patch("requests.post") as post:
            rows = fb_db.select("profiles", "select=id,full_name&id=eq.uid1", "tok")
        self.assertEqual(rows[0]["full_name"], "Asha")
        self.assertTrue(get.called)
        self.assertFalse(post.called)       # no whole-collection query

    def test_missing_id_returns_empty(self):
        with mock.patch("requests.get", return_value=Resp(404)):
            self.assertEqual(fb_db.select("app_settings", "id=eq.1", "tok"), [])

    def test_offline_is_reported(self):
        with mock.patch("requests.post", side_effect=requests.ConnectionError()):
            with self.assertRaises(fb_db.Offline):
                fb_db.select("notices", "", "tok")


class Writes(unittest.TestCase):
    def setUp(self):
        self.auth = mock.patch.object(fb_db.auth, "current", side_effect=lambda t: t)
        self.auth.start()

    def tearDown(self):
        self.auth.stop()

    def test_insert_adds_id_and_time(self):
        with mock.patch("requests.post", return_value=Resp(200, doc("new1", title="Hi"))) as post:
            rows = fb_db.insert("notices", {"title": "Hi"}, "tok")
        self.assertEqual(rows[0]["id"], "new1")
        sent = post.call_args.kwargs["json"]["fields"]
        self.assertIn("created_at", sent)

    def test_update_changes_only_given_fields(self):
        with mock.patch("requests.get", return_value=Resp(200, doc("uid1", full_name="A"))), \
             mock.patch("requests.patch", return_value=Resp(200, doc("uid1", disabled=True))) as patch:
            fb_db.update("profiles", "id=eq.uid1", {"disabled": True}, "tok")
        self.assertEqual(patch.call_args.kwargs["params"], [("updateMask.fieldPaths", "disabled")])
        self.assertEqual(set(patch.call_args.kwargs["json"]["fields"]), {"disabled"})

    def test_delete_removes_each_matching_document(self):
        with mock.patch("requests.get", return_value=Resp(200, doc("n9", title="x"))), \
             mock.patch("requests.delete", return_value=Resp(200)) as delete:
            fb_db.delete("notices", "id=eq.n9", "tok")
        self.assertIn("/notices/n9", delete.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
