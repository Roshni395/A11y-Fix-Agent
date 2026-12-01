import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import trustme
from playwright.sync_api import Error

from app.errors import PageBlocked, PageUnreachable, TLSError
from app.scanner import scan_page
from app.scanner.browser import _navigation_error

LONG_TEXT = "<p>An article about how sites check whether you are human.</p>" * 40

PAGES = {
    # Modelled on the Akamai page that practo.com returned.
    "/akamai": (
        "Challenge Validation",
        '<div id="sec-if-container"><iframe title="Challenge" id="sec-cpt-if" '
        'src="/akamai-frame"></iframe></div>',
    ),
    "/akamai-frame": (
        "",
        "<p>Processing your request.</p><p>Powered and protected by Akamai</p>",
    ),
    "/marker-in-frame": ("Please wait", '<iframe title="c" src="/akamai-frame"></iframe>'),
    "/marker-in-text": ("Shop", "<p>Checking your browser before you continue.</p>"),
    "/mentions-markers": ("Article", f"<p>verify you are human</p>{LONG_TEXT}"),
    "/small": ("Small", "<p>Hello</p>"),
    "/hanging-image": ("Slow image", '<img alt="Chart" src="/hang">'),
    "/hanging-frame": ("Slow frame", '<iframe title="Slow" src="/hang"></iframe>'),
    "/identity": (
        "Identity",
        '<p id="out"></p><script>out.textContent = [navigator.userAgent, innerWidth, '
        "innerHeight, navigator.language].join('|')</script>",
    ),
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/hang":
            time.sleep(15)
            return
        title, body = PAGES.get(self.path, ("Home", "<p>Home</p>"))
        content = (
            f'<!DOCTYPE html><html lang="en"><head><title>{title}</title></head>'
            f"<body><main><h1>Test</h1>{body}</main></body></html>"
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


def serve(server):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture(scope="module")
def server_url():
    server = serve(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def untrusted_https_url():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    trustme.CA().issue_cert("127.0.0.1").configure_cert(context)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.handle_error = lambda *args: None
    serve(server)
    yield f"https://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("path", ["/akamai", "/marker-in-frame", "/marker-in-text"])
def test_bot_check_page_is_blocked(client, server_url, path):
    response = client.post("/scan", json={"url": server_url + path})

    assert response.status_code == 502, response.text
    assert response.json()["error"]["code"] == "page_blocked"


@pytest.mark.parametrize("path", ["/mentions-markers", "/small"])
def test_ordinary_page_is_not_mistaken_for_a_bot_check(client, server_url, path):
    response = client.post("/scan", json={"url": server_url + path})

    assert response.status_code == 201, response.text


@pytest.mark.parametrize("path", ["/hanging-image", "/hanging-frame"])
def test_page_that_never_finishes_loading_is_scanned_with_warning(
    server_url, settings, path
):
    quick = settings.model_copy(update={"scan_timeout_seconds": 3})

    result = scan_page(server_url + path, quick)

    assert "load event" in result.warnings[0]
    assert result.passes_count > 0


def test_browser_identity(server_url, settings):
    html = scan_page(f"{server_url}/identity", settings).page_html

    assert "Chrome/" in html
    assert "HeadlessChrome" not in html
    assert "|1366|768|en-IN" in html


def test_untrusted_certificate(client, untrusted_https_url):
    response = client.post("/scan", json={"url": untrusted_https_url})

    assert response.status_code == 502, response.text
    error = response.json()["error"]
    assert error["code"] == "tls_error"
    assert "ERR_CERT_" in error["message"]


@pytest.mark.parametrize(
    ("net_error", "expected"),
    [
        ("ERR_CERT_DATE_INVALID", TLSError),
        ("ERR_HTTP2_PROTOCOL_ERROR", PageBlocked),
        ("ERR_CONNECTION_RESET", PageUnreachable),
    ],
)
def test_navigation_error_mapping(net_error, expected):
    error = _navigation_error(Error(f"Page.goto: net::{net_error} at https://x.test/"))

    assert type(error) is expected
    assert net_error in str(error)
