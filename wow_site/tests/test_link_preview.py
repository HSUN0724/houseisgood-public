"""外部網址分享預覽的測試；重點是 SSRF 防護。不會真的連外。"""

from __future__ import annotations

import socket

import httpcore
import httpx
import pytest

from backend.integrations import link_preview
from backend.integrations.link_preview import (
    LinkPreviewError,
    LinkPreviewFetcher,
    PublicOnlyTransport,
    check_url,
    is_public_address,
    parse_preview,
)

PAGE = b"""<html><head>
<title>  Fallback   title </title>
<meta property="og:title" content="Partner Sale">
<meta property="og:description" content="20% off everything">
<meta property="og:image" content="/img/share.png">
</head><body></body></html>"""


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.0.10",  # 共用資料庫所在的內網
        "192.168.1.1",
        "169.254.169.254",  # 雲端 metadata
        "100.64.0.10",  # Tailscale CGNAT
        "0.0.0.0",
        "::1",
        "fd00::1",
        "::ffff:10.0.0.1",
        "224.0.0.1",
    ],
)
def test_private_and_special_addresses_are_not_public(address):
    assert is_public_address(address) is False


@pytest.mark.parametrize("address", ["8.8.8.8", "93.184.216.34", "2606:4700:4700::1111"])
def test_internet_addresses_are_public(address):
    assert is_public_address(address) is True


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/x",
        "file:///etc/passwd",
        "http://example.com:8080/",
        "http://user:pass@example.com/",
        "https:///nohost",
    ],
)
def test_check_url_rejects_unsupported_urls(url):
    with pytest.raises(LinkPreviewError):
        check_url(url)


def test_check_url_accepts_default_ports():
    check_url("https://example.com/a?b=c")
    check_url("http://example.com:80/")
    check_url("https://example.com:443/")


def test_parse_preview_reads_open_graph_and_resolves_relative_image():
    title, description, image = parse_preview(PAGE, "https://partner.example/sale/")

    assert title == "Partner Sale"
    assert description == "20% off everything"
    assert image == "https://partner.example/img/share.png"


def test_parse_preview_falls_back_to_title_tag():
    title, description, image = parse_preview(
        b"<html><head><title>  Only \n title </title></head></html>", "https://x.example/"
    )

    assert (title, description, image) == ("Only title", None, None)


# ---- 連線層：真的用 PublicOnlyTransport，但不讓它連外 ----


def test_transport_blocks_literal_private_ip():
    with httpx.Client(transport=PublicOnlyTransport()) as client:
        with pytest.raises(LinkPreviewError, match="內部網路"):
            client.get("http://127.0.0.1/")


def test_transport_blocks_hostnames_resolving_to_private_ips(monkeypatch):
    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("172.16.0.10", port))]

    monkeypatch.setattr(link_preview.socket, "getaddrinfo", fake_getaddrinfo)
    with httpx.Client(transport=PublicOnlyTransport()) as client:
        with pytest.raises(LinkPreviewError, match="內部網路"):
            client.get("https://innocent-looking.example/")


def test_transport_blocks_when_any_resolved_address_is_private(monkeypatch):
    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.1", port)),
        ]

    monkeypatch.setattr(link_preview.socket, "getaddrinfo", fake_getaddrinfo)
    with httpx.Client(transport=PublicOnlyTransport()) as client:
        with pytest.raises(LinkPreviewError):
            client.get("http://mixed.example/")


def test_transport_connects_to_the_checked_ip(monkeypatch):
    """檢查過的 IP 就是實際連線的 IP——不會在檢查後再查一次 DNS。"""

    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    connected = []

    def fake_connect(self, host, port, **kwargs):
        connected.append((host, port))
        raise httpcore.ConnectError("stop here")

    monkeypatch.setattr(link_preview.socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(httpcore.SyncBackend, "connect_tcp", fake_connect)
    with httpx.Client(transport=PublicOnlyTransport()) as client:
        with pytest.raises(httpx.ConnectError):
            client.get("http://partner.example/")

    assert connected == [("93.184.216.34", 80)]


# ---- 抓取流程：用 MockTransport 模擬網站 ----


def fetcher(handler) -> LinkPreviewFetcher:
    return LinkPreviewFetcher(transport=httpx.MockTransport(handler))


def test_fetch_reads_page_then_downloads_the_share_image():
    seen = []

    def handler(request):
        seen.append(str(request.url))
        if request.url.path == "/img/share.png":
            return httpx.Response(200, content=b"PNGDATA", headers={"content-type": "image/png"})
        return httpx.Response(200, content=PAGE, headers={"content-type": "text/html; charset=utf-8"})

    preview = fetcher(handler).fetch("https://partner.example/sale/")

    assert preview.title == "Partner Sale"
    assert preview.image == b"PNGDATA"
    assert seen == ["https://partner.example/sale/", "https://partner.example/img/share.png"]


def test_fetch_accepts_a_direct_image_url():
    def handler(request):
        return httpx.Response(200, content=b"IMG", headers={"content-type": "image/webp"})

    preview = fetcher(handler).fetch("https://cdn.example/banner.webp")

    assert preview.image == b"IMG" and preview.title is None


def test_fetch_keeps_text_when_the_image_fails():
    def handler(request):
        if request.url.path == "/img/share.png":
            return httpx.Response(404)
        return httpx.Response(200, content=PAGE, headers={"content-type": "text/html"})

    preview = fetcher(handler).fetch("https://partner.example/sale/")

    assert preview.title == "Partner Sale" and preview.image is None


def test_fetch_rechecks_every_redirect_hop():
    def handler(request):
        return httpx.Response(302, headers={"location": "http://partner.example:8080/admin"})

    with pytest.raises(LinkPreviewError, match="連接埠"):
        fetcher(handler).fetch("https://partner.example/")


def test_fetch_stops_after_too_many_redirects():
    def handler(request):
        return httpx.Response(302, headers={"location": "/again"})

    with pytest.raises(LinkPreviewError, match="轉址"):
        fetcher(handler).fetch("https://partner.example/")


def test_fetch_rejects_oversized_pages():
    def handler(request):
        return httpx.Response(
            200, content=b"x" * (link_preview.MAX_HTML_BYTES + 1), headers={"content-type": "text/html"}
        )

    with pytest.raises(LinkPreviewError, match="太大"):
        fetcher(handler).fetch("https://partner.example/")


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(404), "404"),
        (httpx.Response(200, content=b"{}", headers={"content-type": "application/json"}), "不是網頁"),
    ],
)
def test_fetch_reports_unusable_responses(response, message):
    with pytest.raises(LinkPreviewError, match=message):
        fetcher(lambda request: response).fetch("https://partner.example/")
