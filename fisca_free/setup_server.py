"""Local-only browser setup configurator (``fisca setup``).

Binds strictly to 127.0.0.1, serves the bundled ``setup_ui`` files with a
strict Content-Security-Policy, rejects foreign Host / Origin headers (DNS
rebinding and cross-site requests) and makes no outbound network calls.
Saving requires a per-session token that is passed to the browser in the
URL fragment, so other local users or processes cannot write the profile.
"""

from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Any

from fisca_free import DISCLAIMER_LONG, __version__
from fisca_free.jurisdictions import base as registry
from fisca_free.models import FILING_TYPES, HARNESSES
from fisca_free.privacy import redact_all
from fisca_free.profile import ProfileError, profile_from_dict
from fisca_free.safepath import UnsafePathError

BIND_HOST = "127.0.0.1"
MAX_BODY = 64 * 1024
TOKEN_HEADER = "X-Fisca-Token"
_ASSET_RE = re.compile(r"^/([a-z0-9][a-z0-9_\-]{0,40}\.(?:html|css|js))$")
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".js": "text/javascript; charset=utf-8"}
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
}


def read_asset(name: str) -> bytes | None:
    ref = resources.files("fisca_free.setup_ui").joinpath(name)
    try:
        return ref.read_bytes()
    except (FileNotFoundError, IsADirectoryError, OSError):
        return None


def meta() -> dict[str, Any]:
    return {
        "version": __version__,
        "disclaimer": DISCLAIMER_LONG,
        "jurisdictions": [p.describe() for p in registry.list_all()],
        "filing_types": list(FILING_TYPES),
        "harnesses": list(HARNESSES),
    }


class SetupHandler(BaseHTTPRequestHandler):
    server_version = "FiscaSetup"
    sys_version = ""
    timeout = 10  # seconds; a stalled client cannot hold a handler thread forever
    workspace: Path = Path(".")
    token: str = ""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return  # keep the terminal quiet and avoid logging request data

    def _allowed_host(self) -> bool:
        port = self.server.server_address[1]
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if self.headers.get("Host", "") not in allowed:
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin in {f"http://{h}" for h in allowed}

    def _valid_token(self) -> bool:
        given = self.headers.get(TOKEN_HEADER, "")
        return bool(self.token) and hmac.compare_digest(given.encode("utf-8"), self.token.encode("utf-8"))

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, payload: Any) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        if not self._allowed_host():
            self._json(403, {"error": "forbidden host or origin"})
            return
        path = self.path.split("?", 1)[0]
        if path == "/api/meta":
            self._json(200, meta())
            return
        if path == "/":
            path = "/index.html"
        m = _ASSET_RE.match(path)
        body = read_asset(m.group(1)) if m else None
        if body is None:
            self._json(404, {"error": "not found"})
            return
        self._send(200, body, CONTENT_TYPES[Path(m.group(1)).suffix])

    do_HEAD = do_GET

    def do_POST(self) -> None:  # noqa: N802
        if not self._allowed_host():
            self._json(403, {"error": "forbidden host or origin"})
            return
        if self.path != "/api/profile":
            self._json(404, {"error": "not found"})
            return
        if not self._valid_token():
            self._json(403, {"error": "missing or invalid session token; reopen the link printed by fisca setup"})
            return
        media_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if media_type != "application/json":
            self._json(415, {"error": "expected application/json"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if length <= 0 or length > MAX_BODY:
            self._json(413, {"error": "invalid body size"})
            return
        try:
            body = self.rfile.read(length)
        except OSError:
            return  # client stalled or went away; nothing to answer
        try:
            data = json.loads(body.decode("utf-8"))
            if not isinstance(data, dict) or data.get("disclaimer_accepted") is not True:
                raise ProfileError("disclaimer_accepted must be true")
            profile = profile_from_dict(data)
        except (ValueError, UnicodeDecodeError, RecursionError, OverflowError) as exc:
            self._json(400, {"error": redact_all(str(exc))[:200] or "invalid profile"})
            return
        from fisca_free.intro import create_workspace

        try:
            create_workspace(self.workspace, profile)
        except UnsafePathError:
            self._json(400, {"error": "a workspace path points outside the workspace folder"})
            return
        except OSError:
            self._json(500, {"error": "could not write the profile in the workspace folder"})
            return
        except Exception:  # noqa: BLE001 - never drop the socket or print a traceback
            self._json(500, {"error": "unexpected error while saving the profile"})
            return
        self._json(200, {"ok": True, "profile": "fisca-profile.json"})


def create_server(workspace: str | os.PathLike[str] = ".", port: int = 0,
                  host: str = BIND_HOST, token: str | None = None) -> ThreadingHTTPServer:
    """Create (but do not start) the setup server. ``port=0`` picks a free port.

    A random per-session token is generated unless one is given; it is
    available as ``server.token`` and must be sent in ``X-Fisca-Token``.
    """
    if host != BIND_HOST:
        raise ValueError("the setup server only binds to 127.0.0.1")
    session_token = token or secrets.token_urlsafe(32)
    handler = type("BoundSetupHandler", (SetupHandler,),
                   {"workspace": Path(workspace).resolve(), "token": session_token})
    server = ThreadingHTTPServer((BIND_HOST, int(port)), handler)
    server.token = session_token  # type: ignore[attr-defined]
    return server


def setup_url(server: ThreadingHTTPServer) -> str:
    """Local URL with the session token in the fragment (never sent over HTTP)."""
    return f"http://127.0.0.1:{server.server_address[1]}/#t={server.token}"  # type: ignore[attr-defined]


def serve(workspace: str | os.PathLike[str] = ".", port: int = 8765, open_browser: bool = True) -> None:
    server = create_server(workspace, port)
    url = setup_url(server)
    print(f"Fisca setup running locally at {url} (Ctrl+C to stop)")
    if open_browser:
        import webbrowser

        threading.Timer(0.3, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
