import json
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from sqviz.packing_io import csv_text
from sqviz.records import BAD_AUTHOR
from sqviz.server import App, bind_server, make_handler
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

    def req(self, path, body=None, raw=None, post=False):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        r = urllib.request.Request(self.base + path, data=data,
                                   method="POST" if (post or data is not None) else "GET")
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


if __name__ == "__main__":
    unittest.main()
