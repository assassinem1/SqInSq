"""Local HTTP server: JSON API over the record store and results watcher, plus static files."""
import argparse
import json
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, unquote, urlparse

from . import certify
from .packing_io import build_square
from .records import BAD_AUTHOR, EPS, MAX_N, RecordStore, build_submission, slugify
from .verify import grid_L, grid_score, verify_layout
from .watcher import ResultsWatcher

CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8"}


# viewer/ is code, beside viewer.py; --root is only the data folder
DEFAULT_STATIC_DIR = Path(__file__).resolve().parent.parent / "viewer"


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def resolve_author(root: Path, cli: Optional[str]) -> str:
    """--author, else `git config user.name`, else empty."""
    if cli:
        return cli
    try:
        out = subprocess.run(["git", "config", "user.name"], cwd=str(root), capture_output=True,
                             timeout=5)
        # bytes decoded leniently: a non-UTF-8 name must not stop the server from starting
        return out.stdout.decode("utf-8", errors="replace").strip() if out.returncode == 0 else ""
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""


class App:
    def __init__(self, root: Path, author: Optional[str], use_mpmath: Optional[bool] = None,
                 static_dir: Optional[Path] = None):
        self.root = Path(root)
        self.static_dir = Path(static_dir) if static_dir else DEFAULT_STATIC_DIR
        for d in ("results", "best", "out"):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.counter = 0
        self.author = resolve_author(self.root, author)
        self.store = RecordStore(self.root / "best", self.root / "out" / ".verify_cache.json",
                                 use_mpmath)
        self.watcher = ResultsWatcher(self.root / "results", self.store, lambda: self.author)

    def tick(self) -> None:
        """One poll + refresh; bumps the counter if anything changed."""
        with self.lock:
            if self.watcher.poll():
                self.counter += 1

    def author_slug(self) -> Optional[str]:
        try:
            return slugify(self.author)
        except ValueError:
            return None


def _sq_json(sq) -> list:
    return [sq.x_str, sq.y_str, sq.a_str]


def _parse_n(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_N:
        raise ApiError(400, f"n must be an integer 1..{MAX_N}")
    return value


def _parse_squares(value) -> list:
    if not isinstance(value, list) or not all(
            isinstance(s, list) and len(s) == 3 and all(isinstance(v, str) for v in s)
            for s in value):
        raise ApiError(400, "squares must be a list of [x, y, angle] string triples")
    return value


def _build(n: int, raw: list) -> list:
    return [build_square(n, i, *s) for i, s in enumerate(raw)]


MAX_SOURCE = 200


def _parse_source(value) -> str:
    """Record "source" label sent by the page: printable text, at most MAX_SOURCE chars."""
    if value is None:
        return "builder"
    if not isinstance(value, str):
        raise ApiError(400, "source must be a string")
    text = "".join(ch if ch.isprintable() else " " for ch in value).strip()[:MAX_SOURCE]
    return text or "builder"


def _int_param(q: dict, key: str) -> int:
    try:
        return int(q[key])
    except (KeyError, ValueError):
        raise ApiError(400, f"{key} must be an integer")


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # keep output quiet
            pass

        # ---- plumbing ----
        def _send(self, status: int, body: bytes, ctype: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, status: int = 200) -> None:
            self._send(status, json.dumps(obj).encode("utf-8"), CONTENT_TYPES[".json"])

        def _body(self) -> dict:
            try:
                length = int(self.headers.get("Content-Length") or 0)
                data = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
            except (ValueError, UnicodeDecodeError):
                raise ApiError(400, "malformed JSON body")
            if not isinstance(data, dict):
                raise ApiError(400, "JSON body must be an object")
            return data

        def _check_host(self) -> None:
            """Only the page's own origin: a rebound DNS name (evil.example -> 127.0.0.1)
            arrives with a foreign Host header."""
            port = self.server.server_address[1]
            allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if port == 80:
                allowed |= {"127.0.0.1", "localhost"}
            if (self.headers.get("Host") or "").strip().lower() not in allowed:
                raise ApiError(403, "forbidden: unexpected Host header")

        def _dispatch(self, fn) -> None:
            try:
                self._check_host()
                fn()
            except ApiError as e:
                self._json({"error": e.message}, e.status)
            except Exception as e:  # noqa: BLE001 - never leave the client hanging
                print(f"server error: {e!r}", file=sys.stderr)
                self._json({"error": f"internal error: {e}"}, 500)

        # ---- GET ----
        def do_GET(self):
            self._dispatch(self._get)

        def _get(self):
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            routes = {"/api/state": lambda: self._state(), "/api/file": lambda: self._file(q),
                      "/api/records": lambda: self._records(), "/api/record": lambda: self._record(q)}
            if url.path in routes:
                return self._json(routes[url.path]())
            if url.path.startswith("/api/"):
                raise ApiError(404, "unknown endpoint")
            self._static(url.path)

        def _state(self) -> dict:
            with app.lock:
                return {"counter": app.counter, "author": app.author,
                        "author_slug": app.author_slug(), "mpmath": app.store.use_mpmath,
                        "mpmath_version": certify.MPMATH_VERSION,
                        "no_author_pending": app.watcher.pending_without_author(),
                        "files": [f.to_json() for f in app.watcher.files()]}

        def _file(self, q: dict) -> dict:
            name = q.get("name", "")
            n = _int_param(q, "n")
            with app.lock:
                if not any(f.name == name for f in app.watcher.files()):
                    raise ApiError(404, f"unknown file {name!r}")
                parsed = app.watcher.parsed(name)
            if n not in parsed.puzzles:
                issue = parsed.issues.get(n) or parsed.file_error or "n not in file"
                return {"name": name, "n": n, "squares": None, "issue": issue}
            return {"name": name, "n": n, "squares": [_sq_json(s) for s in parsed.puzzles[n]],
                    "issue": parsed.issues.get(n)}

        def _records(self) -> dict:
            with app.lock:
                rows = []
                for n in app.store.all_ns():
                    best = app.store.team_best(n)
                    rows.append({"n": n, "best": best.to_json() if best else None,
                                 "authors": [r.to_json() for r in app.store.records(n)]})
                total = 0.0
                for n in range(1, MAX_N + 1):
                    b = app.store.team_best(n)
                    total += b.score if b and b.L < grid_L(n) - EPS else grid_score(n)
                return {"author_slug": app.author_slug(), "total_score": total, "records": rows}

        def _record(self, q: dict) -> dict:
            n = _int_param(q, "n")
            slug = q.get("author") or None
            with app.lock:
                try:
                    squares = app.store.load(n, slug)
                except KeyError as e:
                    raise ApiError(404, str(e.args[0]))
                if slug is None:
                    slug = app.store.team_best(n).slug
            return {"n": n, "slug": slug, "squares": [_sq_json(s) for s in squares]}

        def _static(self, path: str) -> None:
            rel = unquote(path).lstrip("/") or "index.html"
            base = app.static_dir.resolve()
            try:
                target = (base / rel).resolve()
            except (OSError, ValueError):
                raise ApiError(404, "not found")
            if base not in target.parents or not target.is_file():
                raise ApiError(404, "not found")
            ctype = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
            self._send(200, target.read_bytes(), ctype)

        # ---- POST ----
        def do_POST(self):
            self._dispatch(self._post)

        def _post(self):
            # a cross-site form or text/plain fetch cannot send application/json without a
            # CORS preflight, which this server never answers
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype != "application/json":
                raise ApiError(415, "Content-Type must be application/json")
            path = urlparse(self.path).path
            if path == "/api/check":
                return self._json(self._check(self._body()))
            if path == "/api/record":
                return self._json(self._save(self._body()))
            if path == "/api/author":
                return self._json(self._set_author(self._body()))
            if path == "/api/submission":
                return self._json(self._submission())
            raise ApiError(404, "unknown endpoint")

        def _check(self, body: dict) -> dict:
            n, raw = _parse_n(body.get("n")), _parse_squares(body.get("squares"))
            try:
                squares = _build(n, raw)
            except ValueError as e:
                return {"ok": False, "reason": str(e)}
            with app.lock:
                use_mpmath = app.store.use_mpmath
            return verify_layout(n, squares, use_mpmath=use_mpmath).to_json()   # outside the lock

        def _save(self, body: dict) -> dict:
            n, raw = _parse_n(body.get("n")), _parse_squares(body.get("squares"))
            source = _parse_source(body.get("source"))
            try:
                squares = _build(n, raw)
            except ValueError as e:
                return {"saved": False, "reason": str(e), "verdict": None}
            with app.lock:
                res = app.store.try_save(n, squares, app.author, source)
                if res.saved:
                    app.counter += 1
                return res.to_json()

        def _set_author(self, body: dict) -> dict:
            name = body.get("name")
            if not isinstance(name, str):
                raise ApiError(400, "name must be a string")
            try:
                slug = slugify(name)
            except ValueError:
                raise ApiError(400, BAD_AUTHOR)
            with app.lock:
                app.author = name.strip()
                app.watcher.reingest_all()
                app.counter += 1
                return {"author": app.author, "author_slug": slug}

        def _submission(self) -> dict:
            with app.lock:
                rep = build_submission(app.store, app.root / "out" / "submission.csv")
            return {"path": rep.path, "total_score": rep.total_score,
                    "used_records": rep.used_records,
                    "fallback": {str(n): s for n, s in rep.fallback.items()}}

    return Handler


def _tick_loop(app: App, interval: float = 2.0) -> None:
    while True:
        try:
            app.tick()
        except Exception as e:  # noqa: BLE001 - a bad file must never kill the watcher
            print(f"watcher error: {e!r}", file=sys.stderr)
        threading.Event().wait(interval)


class _Server(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second socket bind an already-listening port.
    allow_reuse_address = False


def bind_server(handler_cls, port: int, tries: int = 10) -> ThreadingHTTPServer:
    """Bind 127.0.0.1 on the first free port in port..port+tries-1."""
    for p in range(port, port + tries):
        try:
            return _Server(("127.0.0.1", p), handler_cls)
        except OSError:
            continue
    raise OSError(f"no free port in {port}..{port + tries - 1}")


def main(argv: Optional[list] = None) -> None:
    ap = argparse.ArgumentParser(description="Packing Viewer local server")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--root", default=".")
    ap.add_argument("--author", default=None)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)

    app = App(Path(args.root).resolve(), args.author)
    try:
        server = bind_server(make_handler(app), args.port)
    except OSError as e:
        sys.exit(str(e))
    threading.Thread(target=_tick_loop, args=(app,), daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    print(f"Packing Viewer on {url}  (exact check: {'on' if app.store.use_mpmath else 'off'})")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
