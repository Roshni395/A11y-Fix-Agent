import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.config import get_settings
from app.main import app
from app.scanner import guard

PAGE = (
    '<!DOCTYPE html><html lang="en"><head><title>{title}</title></head>'
    "<body><main><h1>Test</h1>{body}</main></body></html>"
)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body="", title="Test page", headers=()):
        content = PAGE.format(title=title, body=body).encode()
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        # 127.0.0.2 stands in for an internal host.
        internal = f"http://127.0.0.2:{self.server.server_port}/"
        if self.path.startswith("/status/"):
            self.reply(int(self.path.rsplit("/", 1)[1]))
        elif self.path == "/challenge":
            self.reply(200, title="Just a moment...")
        elif self.path == "/slow":
            time.sleep(3)
        elif self.path == "/polling":
            self.reply(200, "<script>setInterval(() => fetch('/ping'), 100)</script>")
        elif self.path == "/redirect-internal":
            self.reply(302, headers=[("Location", internal)])
        elif self.path == "/script-redirect-internal":
            self.reply(200, f"<script>location = '{internal}'</script>")
        elif self.path == "/embeds-internal":
            self.reply(200, f'<img alt="Internal" src="{internal}">')
        else:
            self.reply(200)


@pytest.fixture(scope="module")
def server_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def override(**values):
    settings = app.dependency_overrides[get_settings]().model_copy(update=values)
    app.dependency_overrides[get_settings] = lambda: settings


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    error = response.json()["error"]
    assert error["code"] == code
    assert error["message"]


@pytest.mark.parametrize(
    "url",
    [
        "",
        "not a url",
        "example.com",
        "ftp://example.com",
        "file:///C:/Windows/win.ini",
        "javascript:alert(1)",
        "http://",
        "http://example.com:99999",
        "http://user:secret@example.com",
    ],
)
def test_invalid_url(client, url):
    assert_error(client.post("/scan", json={"url": url}), 422, "invalid_url")


def test_missing_url(client):
    assert_error(client.post("/scan", json={}), 422, "invalid_request")


def test_unknown_scan(client):
    assert_error(client.get("/scan/999"), 404, "not_found")


def test_private_urls_are_blocked_by_default(monkeypatch):
    from app.config import Settings

    monkeypatch.delenv("ALLOW_PRIVATE_URLS", raising=False)

    assert Settings(_env_file=None).allow_private_urls is False


@pytest.mark.parametrize(
    "host",
    [
        "localhost",
        "127.0.0.1",
        "10.0.0.1",
        "172.16.0.1",
        "172.31.255.255",
        "192.168.1.1",
        "169.254.169.254",
        "0.0.0.0",
        "[::1]",
        "[fd00::1]",
        "[::ffff:127.0.0.1]",
        "[64:ff9b::a00:1]",
    ],
)
def test_private_address_is_rejected(client, host):
    override(allow_private_urls=False)

    response = client.post("/scan", json={"url": f"http://{host}/"})

    assert_error(response, 422, "blocked_address")


@pytest.fixture
def only_internal_is_private(client, monkeypatch):
    override(allow_private_urls=False)
    monkeypatch.setattr(guard, "is_public", lambda address: address == "127.0.0.1")


@pytest.mark.parametrize("path", ["/redirect-internal", "/script-redirect-internal"])
def test_redirect_to_private_address_is_rejected(
    client, server_url, only_internal_is_private, path
):
    response = client.post("/scan", json={"url": server_url + path})

    assert_error(response, 422, "blocked_address")


def test_request_to_private_address_is_blocked_with_warning(
    client, server_url, only_internal_is_private
):
    response = client.post("/scan", json={"url": f"{server_url}/embeds-internal"})

    assert response.status_code == 201, response.text
    assert "127.0.0.2" in response.json()["warnings"][0]


def test_timeout(client, server_url):
    override(scan_timeout_seconds=1)

    response = client.post("/scan", json={"url": f"{server_url}/slow"})

    assert_error(response, 504, "timeout")


def test_busy_network_scans_with_warning(client, server_url):
    override(network_idle_timeout_seconds=1)

    response = client.post("/scan", json={"url": f"{server_url}/polling"})

    assert response.status_code == 201, response.text
    assert "idle" in response.json()["warnings"][0]


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("/status/403", "page_blocked"),
        ("/status/429", "page_blocked"),
        ("/challenge", "page_blocked"),
        ("/status/404", "http_error"),
        ("/status/500", "http_error"),
    ],
)
def test_error_pages(client, server_url, path, code):
    assert_error(client.post("/scan", json={"url": server_url + path}), 502, code)


@pytest.mark.parametrize(
    "url",
    ["http://nonexistent.invalid/", "http://127.0.0.1:1/", "https://127.0.0.1:1/"],
)
def test_unreachable(client, url):
    assert_error(client.post("/scan", json={"url": url}), 502, "unreachable")
