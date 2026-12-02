"""Local transport and workspace lifecycle shared by the native and browser launchers."""
import argparse
from hmac import compare_digest
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import secrets
import sqlite3
import sys
from threading import Lock, Thread, Timer
import time
from urllib.parse import parse_qs, urlsplit
import webbrowser

from jobs import BusyError, ResearchJobs

WEB = Path(__file__).resolve().parent / "web"
DATA_DIR = Path.home() / "Library" / "Application Support" / "PROSPECTRA"
WORKSPACE_ACTIONS = {"state", "review", "save", "edit", "import-preview", "import", "export", "suppress", "backup", "restore",
                     "project", "project-export", "project-rename"}
MAX_BODY = 48 * 1024 * 1024


def json_response(status, data):
    return status, "application/json; charset=utf-8", json.dumps(data, ensure_ascii=False, allow_nan=False).encode()


class Runtime:
    def __init__(self, root):
        self.root = Path(root)
        self.stores = {}
        self.lock = Lock()
        self.jobs = ResearchJobs()

    def store(self, mode):
        from workspace import Workspace
        with self.lock:
            if mode not in self.stores:
                self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
                self.stores[mode] = Workspace(self.root / ("demo.sqlite3" if mode == "demo" else "workspace.sqlite3"))
            return self.stores[mode]


def dispatch(method, target, raw, actions, service_error, runtime=None, mode="local"):
    parts = urlsplit(target)
    path = parts.path
    if method == "GET":
        if path == "/api/status":
            from firecrawl_reader import executable
            from research_agent import codex_executable
            return json_response(200, {"live": True, "version": "1.2.0",
                "workspace": mode, "firecrawl_available": executable() is not None,
                "codex_cli_available": codex_executable() is not None,
                "registry_key_configured": bool(os.environ.get("PROSPECTRA_COMPANIES_HOUSE_KEY"))})
        if path == "/demo-source":
            from demo_sources import document
            doc = document(parse_qs(parts.query).get("url", [""])[0])
            if doc is not None:
                return 200, "text/html; charset=utf-8", doc.encode()
        if path in ("/", "/index.html", "/style.css", "/app.js"):
            item = WEB / ("index.html" if path == "/" else path[1:])
            if item.is_file():
                return 200, (mimetypes.guess_type(item.name)[0] or "text/plain") + "; charset=utf-8", item.read_bytes()
        if runtime and path == "/api/workspace":
            return json_response(200, runtime.store(mode).call("state", {}))
        if runtime and path.startswith("/api/jobs/"):
            try:
                return json_response(200, runtime.jobs.get(mode, path.split("/")[-1]))
            except KeyError:
                return json_response(404, {"error": "Job unavailable. Open collection history for completed runs."})
    if method == "POST":
        try:
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError
        except (ValueError, UnicodeError, RecursionError):
            return json_response(400, {"error": "Send a valid JSON object."})
        try:
            if path in actions and path != "/api/research":
                return json_response(200, actions[path](payload))
            if runtime and path == "/api/jobs":
                kind = payload.get("kind")
                if not isinstance(kind, str) or "/api/" + kind not in actions:
                    raise ValueError("Choose a supported research source.")
                from demo_sources import is_fixture
                sample = kind in {"scan", "directory"} and is_fixture(str(payload.get("site") or payload.get("url") or ""))
                if (mode == "demo") != sample:
                    raise ValueError("Use the sample studio in Demo, or switch to the private workspace for live research." if mode == "demo" else "Open the demo workspace to use sample publications.")
                return json_response(202, runtime.jobs.start(mode, runtime.store(mode), kind, payload, actions["/api/" + kind]))
            action = path.removeprefix("/api/workspace/")
            if runtime and path.startswith("/api/workspace/") and action in WORKSPACE_ACTIONS:
                return json_response(200, runtime.store(mode).call(action, payload))
        except service_error as exc:
            return json_response(exc.status, {"error": str(exc)})
        except BusyError as exc:
            return json_response(429, {"error": str(exc)})
        except (ValueError, TypeError, KeyError) as exc:
            return json_response(400, {"error": str(exc) if isinstance(exc, ValueError) else "An input field was missing or invalid."})
    return json_response(404, {"error": "Page not found."})


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port, entry_point, data_dir):
        self.entry_point = entry_point
        self.runtime = Runtime(data_dir)
        self.launch_token = secrets.token_urlsafe(32)
        self.session = secrets.token_urlsafe(32)
        self.session_lock = Lock()
        super().__init__(("127.0.0.1", port), Handler)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, method):
        host = self.headers.get("Host")
        expected = f"127.0.0.1:{self.server.server_port}"
        origin = self.headers.get("Origin")
        extra = {}
        try:
            if host != expected or (origin and origin != "http://" + expected):
                status, mime, body = json_response(403, {"error": "Open PROSPECTRA from its local launcher."})
            elif method == "GET" and self.path.startswith("/launch/"):
                token = self.path[len("/launch/"):]
                with self.server.session_lock:
                    authorized = bool(token) and compare_digest(token, self.server.launch_token)
                    if authorized:
                        self.server.launch_token = ""
                if authorized:
                    extra = {"Location": "/", "Set-Cookie": f"prospectra_{self.server.server_port}={self.server.session}; Path=/; HttpOnly; SameSite=Strict"}
                    status, mime, body = 303, "text/plain", b""
                else:
                    status, mime, body = json_response(403, {"error": "This launch link has expired. Reopen PROSPECTRA."})
            elif not self.authenticated():
                status, mime, body = json_response(403, {"error": "Open the app or use the link printed by the launcher."})
            elif method == "POST" and self.headers.get_content_type() != "application/json":
                status, mime, body = json_response(415, {"error": "JSON content is required."})
            else:
                length = int(self.headers.get("Content-Length", "0"))
                if length < 0 or length > MAX_BODY:
                    status, mime, body = json_response(413, {"error": "This file exceeds the 48 MB request limit. Import smaller batches."})
                else:
                    mode = "demo" if self.headers.get("X-Prospectra-Workspace") == "demo" else "local"
                    body_in = self.rfile.read(length) if method == "POST" else b""
                    status, mime, body = self.server.entry_point(method, self.path, body_in, self.server.runtime, mode)
        except (ValueError, UnicodeError):
            status, mime, body = json_response(400, {"error": "The request could not be processed."})
        except (sqlite3.Error, OSError):
            status, mime, body = json_response(500, {"error": "The local workspace could not be read or written. Check disk space and folder permissions."})
        self.send_response(status)
        headers = {"Content-Type": mime, "Content-Length": str(len(body)), "Cache-Control": "no-store",
                   "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                   "Content-Security-Policy": "default-src 'self'; connect-src 'self'; img-src 'self' data:; script-src 'self'; style-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"}
        for name, value in (headers | extra).items():
            self.send_header(name, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def authenticated(self):
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
            token = cookies.get(f"prospectra_{self.server.server_port}")
            return bool(token and compare_digest(token.value, self.server.session))
        except (CookieError, TypeError):
            return False

    def do_GET(self):
        self.respond("GET")

    def do_POST(self):
        self.respond("POST")


def run(entry_point):
    parser = argparse.ArgumentParser(description="Open the PROSPECTRA local workspace.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--data-dir", type=Path, default=Path(os.environ.get("PROSPECTRA_DATA_DIR", DATA_DIR)))
    parser.add_argument("--parent-pid", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        server = LocalServer(args.port, entry_point, args.data_dir)
    except OSError as exc:
        parser.exit(1, f"Could not open the local service on port {args.port}. Use --port 0 to choose a free port. ({exc})\n")
    url = f"http://127.0.0.1:{server.server_port}/launch/{server.launch_token}"
    print(url, flush=True)
    if not args.no_browser:
        Timer(0.1, webbrowser.open, args=(url,)).start()
    if args.parent_pid:
        def monitor_parent():
            while os.getppid() == args.parent_pid:
                time.sleep(1)
            server.shutdown()
        Thread(target=monitor_parent, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
