import json
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from sqviz import server
from sqviz.packing_io import csv_text
from sqviz.records import BAD_AUTHOR
from sqviz.server import App, bind_server, make_handler, resolve_author
from tests.test_records import diamond_1e5
from tests.test_watcher import diamond

REPO = Path(__file__).resolve().parent.parent


class ServerCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        shutil.copytree(REPO / "viewer", self.root / "viewer")
        self.app = App(self.root, "Wen W.", use_mpmath=False,
                       static_dir=self.root / "viewer")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self._stop)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.tri = [[q.x_str, q.y_str, q.a_str] for q in diamond()]

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()

    def req(self, path, body=None, raw=None, post=False, headers=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        method = "POST" if (post or data is not None) else "GET"
        hdrs = {"Content-Type": "application/json"} if method == "POST" else {}
        hdrs.update(headers or {})
        r = urllib.request.Request(self.base + path, data=data, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            txt = e.read()
            try:
                return e.code, json.loads(txt)
            except ValueError:
                return e.code, txt

    def test_state_and_file(self):
        (self.root / "results" / "a.csv").write_text(csv_text({5: diamond()}), encoding="utf-8")
        self.app.tick()
        self.app.tick()
        st, state = self.req("/api/state")
        self.assertEqual(st, 200)
        self.assertEqual(state["files"][0]["ns"], [5])
        self.assertEqual(state["author_slug"], "wen-w")
        self.assertFalse(state["mpmath"])
        st, f = self.req("/api/file?name=a.csv&n=5")
        self.assertEqual(f["squares"], self.tri)
        st, f = self.req("/api/file?name=a.csv&n=7")
        self.assertEqual((st, f["squares"], f["issue"]), (200, None, "n not in file"))
        self.assertEqual(self.req("/api/file?name=a.csv&n=x")[0], 400)

    def test_rejects_path_traversal(self):
        (self.root / "secret.txt").write_text("secret", encoding="utf-8")
        (self.root / "best").mkdir(exist_ok=True)
        (self.root / "best" / "x.csv").write_text(csv_text({5: diamond()}), encoding="utf-8")
        self.assertEqual(self.req("/api/file?name=../best/x.csv&n=5")[0], 404)
        self.assertEqual(self.req("/../secret.txt")[0], 404)
        self.assertEqual(self.req("/%2e%2e/secret.txt")[0], 404)
        with urllib.request.urlopen(self.base + "/") as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/html", resp.headers["Content-Type"])

    def test_check_and_save(self):
        st, v = self.req("/api/check", {"n": 5, "squares": self.tri})
        self.assertTrue(v["ok"])
        st, r = self.req("/api/record", {"n": 5, "squares": self.tri})
        self.assertTrue(r["saved"])
        st, r = self.req("/api/record", {"n": 5, "squares": self.tri})
        self.assertFalse(r["saved"])
        st, recs = self.req("/api/records")
        self.assertEqual(recs["records"][0]["n"], 5)
        self.assertGreater(recs["total_score"], 0)
        st, rec = self.req("/api/record?n=5")
        self.assertEqual((rec["slug"], rec["squares"]), ("wen-w", self.tri))
        self.assertEqual(self.req("/api/record?n=6")[0], 404)
        self.assertEqual(recs["records"][0]["best"]["source"], "builder")   # default label

    def test_save_source_label(self):
        """The page names where a builder layout came from (finding M8)."""
        worse = [[q.x_str, q.y_str, q.a_str] for q in diamond_1e5()]
        st, r = self.req("/api/record", {"n": 5, "squares": worse, "source": "x\n" + "y" * 500})
        self.assertTrue(r["saved"], r)
        st, recs = self.req("/api/records")
        self.assertEqual(recs["records"][0]["best"]["source"], "x " + "y" * 198)
        label = "builder (from results/run 7.csv)"
        st, r = self.req("/api/record", {"n": 5, "squares": self.tri, "source": label})
        self.assertTrue(r["saved"], r)
        st, recs = self.req("/api/records")
        self.assertEqual(recs["records"][0]["best"]["source"], label)
        st, r = self.req("/api/record", {"n": 5, "squares": self.tri, "source": 3})
        self.assertEqual(st, 400)

    def test_check_verifies_outside_app_lock(self):
        owned = []
        real = server.verify_layout

        def spy(*a, **kw):
            owned.append(self.app.lock._is_owned())
            return real(*a, **kw)
        with mock.patch.object(server, "verify_layout", side_effect=spy):
            st, v = self.req("/api/check", {"n": 5, "squares": self.tri})
        self.assertTrue(v["ok"])
        self.assertEqual(owned, [False])

    def test_post_needs_json_content_type(self):
        """A cross-site form/text POST cannot change state (finding M3)."""
        body = json.dumps({"name": "Mallory"}).encode()
        for ctype in ("text/plain", "application/x-www-form-urlencoded", "multipart/form-data"):
            st, r = self.req("/api/author", raw=body, headers={"Content-Type": ctype})
            self.assertEqual(st, 415, ctype)
        self.assertEqual(self.req("/api/submission", post=True, headers={"Content-Type": "text/plain"})[0], 415)
        self.assertFalse((self.root / "out" / "submission.csv").exists())
        self.assertEqual(self.app.author, "Wen W.")
        st, r = self.req("/api/author", raw=body,
                         headers={"Content-Type": "application/json; charset=utf-8"})
        self.assertEqual((st, r["author"]), (200, "Mallory"))

    def test_rejects_foreign_host(self):
        """DNS-rebinding guard: only 127.0.0.1:<port> / localhost:<port> (finding M3)."""
        port = self.server.server_address[1]
        for host in ("evil.example", f"evil.example:{port}", "127.0.0.1:1"):
            st, r = self.req("/api/author", {"name": "Mallory"}, headers={"Host": host})
            self.assertEqual(st, 403, host)
            self.assertEqual(self.req("/api/state", headers={"Host": host})[0], 403, host)
        self.assertEqual(self.app.author, "Wen W.")
        self.assertEqual(self.req("/api/state", headers={"Host": f"localhost:{port}"})[0], 200)
        self.assertEqual(self.req("/api/state", headers={"Host": f"LOCALHOST:{port}"})[0], 200)

    def test_state_counts_improvements_without_author(self):
        """Finding M9: the page can say how many improvements wait for an author name."""
        self.app.author = ""
        (self.root / "results" / "a.csv").write_text(csv_text({5: diamond()}), encoding="utf-8")
        self.app.tick()
        self.app.tick()
        st, state = self.req("/api/state")
        self.assertEqual(state["no_author_pending"], 1)
        self.req("/api/author", {"name": "Wen W."})
        st, state = self.req("/api/state")
        self.assertEqual(state["no_author_pending"], 0)

    def test_check_rejects_non_decimal(self):
        for bad in ("NaN", "Infinity", "", "1/2"):
            sq = [list(s) for s in self.tri]
            sq[0][0] = bad
            st, v = self.req("/api/check", {"n": 5, "squares": sq})
            self.assertFalse(v["ok"])
            self.assertIn("not a decimal number", v["reason"])
            st, r = self.req("/api/record", {"n": 5, "squares": sq})
            self.assertFalse(r["saved"])
            self.assertIsNone(r["verdict"])

    def test_port_fallback(self):
        port = self.server.server_address[1]
        other = bind_server(make_handler(self.app), port)
        self.addCleanup(other.server_close)
        self.assertEqual(other.server_address[1], port + 1)

    def test_bad_requests(self):
        self.assertEqual(self.req("/api/check", raw=b"{nope")[0], 400)
        self.assertEqual(self.req("/api/check", {"n": 5})[0], 400)
        self.assertEqual(self.req("/api/check", {"n": 0, "squares": []})[0], 400)

    def test_author_endpoint(self):
        st, r = self.req("/api/author", {"name": "温伟"})
        self.assertEqual((st, r["error"]), (400, BAD_AUTHOR))
        st, r = self.req("/api/author", {"name": "Wen W."})
        self.assertEqual(r["author_slug"], "wen-w")

    def test_submission_endpoint(self):
        st, r = self.req("/api/submission", post=True)
        self.assertTrue(r["path"].replace("\\", "/").endswith("out/submission.csv"))
        self.assertTrue(Path(r["path"]).exists())


class TestResolveAuthor(unittest.TestCase):
    def test_non_utf8_git_name(self):
        """Finding M10: undecodable git output must not crash startup."""
        done = subprocess.CompletedProcess(["git"], 0, stdout=b"W" + bytes([0xFF]) + b"en W.\n", stderr=b"")
        with mock.patch.object(server.subprocess, "run", return_value=done):
            self.assertEqual(resolve_author(Path("."), None), "W\ufffden W.")
        with mock.patch.object(server.subprocess, "run", side_effect=OSError("no git")):
            self.assertEqual(resolve_author(Path("."), None), "")
        self.assertEqual(resolve_author(Path("."), "Cli"), "Cli")


if __name__ == "__main__":
    unittest.main()
