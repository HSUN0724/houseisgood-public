"""讀取外部網址的分享預覽（`og:image`、`og:title`、`og:description`）。

給後台「搜尋頁輪播」只填網址、不上傳圖片時使用。後端替使用者連外，必須防
SSRF：

* 只接受 http(s)、預設連接埠（80／443），不走環境變數裡的 proxy；
* 每次連線（含轉址後的下一站）都先查 DNS，任一筆位址不是公開網路就拒絕，
  並**直接連到檢查過的那個 IP**——不在檢查後再查一次 DNS，避免 DNS rebinding；
* 轉址自己處理、最多 3 次，每一站都重新檢查；
* 網頁最多讀 1 MB、圖片最多 5 MB，連線 5 秒、整體 10 秒逾時。
"""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpcore
import httpx
from bs4 import BeautifulSoup

MAX_HTML_BYTES = 1024 * 1024
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 3
TIMEOUT = httpx.Timeout(10.0, connect=5.0)
USER_AGENT = "Mozilla/5.0 (compatible; WOWLinkPreview/1.0; +https://wow.idv.tw)"


class LinkPreviewError(Exception):
    """讀不到預覽；訊息會直接顯示在後台。"""


@dataclass(frozen=True)
class LinkPreview:
    title: str | None
    description: str | None
    #: 預覽圖的原始位元組；網站沒有設定或下載失敗時為 None。
    image: bytes | None


def is_public_address(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    # IPv4-mapped IPv6（::ffff:10.0.0.1）要拆開看真正的位址。
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def resolve_public(host: str, port: int) -> str:
    """查 DNS 並確認每一筆都是公開位址，回傳要連的那一個。"""

    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise LinkPreviewError("找不到這個網站") from error
    addresses = [info[4][0] for info in infos]
    if not addresses:
        raise LinkPreviewError("找不到這個網站")
    if not all(is_public_address(address) for address in addresses):
        raise LinkPreviewError("不允許連到內部網路的位址")
    return addresses[0]


class _PublicOnlyBackend(httpcore.NetworkBackend):
    """連線前檢查位址，並直接連到檢查過的 IP。TLS 的 SNI／憑證仍用原本的主機名。"""

    def __init__(self) -> None:
        self._inner = httpcore.SyncBackend()

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        address = resolve_public(host, port)
        return self._inner.connect_tcp(
            address,
            port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )

    def connect_unix_socket(self, path, timeout=None, socket_options=None):
        raise LinkPreviewError("不支援的連線方式")

    def sleep(self, seconds: float) -> None:
        self._inner.sleep(seconds)


class PublicOnlyTransport(httpx.HTTPTransport):
    def __init__(self) -> None:
        super().__init__(trust_env=False)
        # httpx 沒有公開 network_backend 參數，只能換掉內部的連線池；
        # tests/test_link_preview.py 會確認內網位址真的被擋下。
        self._pool = httpcore.ConnectionPool(
            ssl_context=httpx.create_ssl_context(trust_env=False),
            max_connections=4,
            network_backend=_PublicOnlyBackend(),
        )


def check_url(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise LinkPreviewError("網址必須是 http 或 https")
    if parts.username or parts.password:
        raise LinkPreviewError("網址不能包含帳號密碼")
    try:
        port = parts.port
    except ValueError as error:
        raise LinkPreviewError("網址的連接埠不正確") from error
    if port not in (None, 80, 443):
        raise LinkPreviewError("只支援預設連接埠（80／443）")


def _meta(soup: BeautifulSoup, *names: str) -> str | None:
    for name in names:
        tag = soup.find("meta", attrs={"property": name}) or soup.find(
            "meta", attrs={"name": name}
        )
        content = tag.get("content") if tag else None
        if isinstance(content, str) and content.strip():
            return " ".join(content.split())
    return None


def parse_preview(html: bytes, base_url: str) -> tuple[str | None, str | None, str | None]:
    """從網頁抓出（標題, 說明, 預覽圖的絕對網址）。"""

    soup = BeautifulSoup(html, "html.parser")
    title = _meta(soup, "og:title", "twitter:title")
    if not title and soup.title and soup.title.string:
        title = " ".join(soup.title.string.split()) or None
    description = _meta(soup, "og:description", "twitter:description", "description")
    image = _meta(soup, "og:image:secure_url", "og:image", "twitter:image", "twitter:image:src")
    return (
        title[:100] if title else None,
        description[:200] if description else None,
        urljoin(base_url, image) if image else None,
    )


class LinkPreviewFetcher:
    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport

    def fetch(self, url: str) -> LinkPreview:
        with httpx.Client(
            transport=self._transport or PublicOnlyTransport(),
            timeout=TIMEOUT,
            follow_redirects=False,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,image/*;q=0.8"},
        ) as client:
            body, content_type, final_url = self._get(client, url, MAX_HTML_BYTES)
            # 直接貼圖片網址也可以。
            if content_type.startswith("image/"):
                return LinkPreview(title=None, description=None, image=body)
            if "html" not in content_type:
                raise LinkPreviewError("這個網址不是網頁")

            title, description, image_url = parse_preview(body, final_url)
            image = None
            if image_url:
                try:
                    image, _, _ = self._get(client, image_url, MAX_IMAGE_BYTES)
                except (LinkPreviewError, httpx.HTTPError):
                    # 圖抓不到就退回文字卡片，不讓整個新增失敗。
                    image = None
            return LinkPreview(title=title, description=description, image=image)

    def _get(self, client: httpx.Client, url: str, limit: int) -> tuple[bytes, str, str]:
        for _ in range(MAX_REDIRECTS + 1):
            check_url(url)
            try:
                with client.stream("GET", url) as response:
                    if response.is_redirect:
                        location = response.headers.get("location")
                        if not location:
                            raise LinkPreviewError("網站回傳了無效的轉址")
                        url = urljoin(url, location)
                        continue
                    if response.status_code >= 400:
                        raise LinkPreviewError(f"網站回應 {response.status_code}")
                    content_type = response.headers.get("content-type", "").lower()
                    chunks, size = [], 0
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if size > limit:
                            raise LinkPreviewError("網頁或圖片太大")
                        chunks.append(chunk)
                    return b"".join(chunks), content_type, url
            except httpx.TimeoutException as error:
                raise LinkPreviewError("網站回應逾時") from error
            except httpx.HTTPError as error:
                # _PublicOnlyBackend 丟出的 LinkPreviewError 可能被 httpx 包起來。
                cause = error.__cause__ or error.__context__
                if isinstance(cause, LinkPreviewError):
                    raise cause from error
                raise LinkPreviewError("無法連線到這個網站") from error
        raise LinkPreviewError("轉址次數太多")
