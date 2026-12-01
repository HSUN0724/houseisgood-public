"""搜尋頁推廣輪播的測試（真實 service + 假 repository／物件儲存）。"""

from __future__ import annotations

import io
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from backend.deps import get_promo_service
from backend.integrations.link_preview import LinkPreview, LinkPreviewError
from backend.models.promo import PromoSlide
from backend.routers.admin_auth import require_admin
from backend.routers.admin_promos import router as admin_router
from backend.routers.promos import router as public_router
from backend.security.admin_permissions import Role, permissions_for
from backend.services.admin_auth_service import AdminPrincipal
from backend.services.promo_service import (
    PromoFields,
    PromoService,
    PromoValidationError,
    validate_link,
)
from tests.admin_fakes import FakeAuditRepository, FakeUnitOfWork

ORIGIN = {"Origin": "http://localhost:3000"}
NOW = datetime(2026, 11, 5, 12, tzinfo=timezone.utc)


def png_bytes(size=(8, 4)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, "green").save(buffer, format="PNG")
    return buffer.getvalue()


class FakePromoRepository:
    def __init__(self) -> None:
        self.rows: list[PromoSlide] = []
        self.fail_on_add = False

    def list_all(self):
        return sorted(self.rows, key=lambda row: (row.sort_order, row.promo_id))

    def list_active(self, now, limit):
        return [
            row
            for row in self.list_all()
            if row.enabled
            and (row.starts_at is None or row.starts_at <= now)
            and (row.ends_at is None or row.ends_at > now)
        ][:limit]

    def get(self, promo_id):
        return next((row for row in self.rows if row.promo_id == promo_id), None)

    def next_sort_order(self):
        return max((row.sort_order for row in self.rows), default=-1) + 1

    def add(self, slide):
        if self.fail_on_add:
            raise RuntimeError("db down")
        slide.promo_id = len(self.rows) + 1
        slide.created_at = slide.updated_at = NOW
        self.rows.append(slide)

    def delete(self, slide):
        self.rows.remove(slide)


class FakeStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key, data, content_type):
        self.objects[key] = data

    def get(self, key):
        return self.objects[key]

    def delete(self, key):
        self.objects.pop(key, None)

    def url(self, key):
        return f"http://s3.test/rental-images/{key}"


class FakePreviews:
    def __init__(self) -> None:
        self.preview = LinkPreview(title=None, description=None, image=None)
        self.error: LinkPreviewError | None = None
        self.urls: list[str] = []

    def fetch(self, url):
        self.urls.append(url)
        if self.error:
            raise self.error
        return self.preview


def build(role: Role = Role.OPERATOR, previews: FakePreviews | None = None):
    promos = FakePromoRepository()
    audits = FakeAuditRepository()
    uow = FakeUnitOfWork()
    storage = FakeStorage()
    service = PromoService(promos, audits, uow, storage, previews or FakePreviews())

    app = FastAPI()
    app.include_router(public_router, prefix="/api")
    app.include_router(admin_router, prefix="/api")
    app.dependency_overrides[get_promo_service] = lambda: service
    app.dependency_overrides[require_admin] = lambda: AdminPrincipal(
        admin_id=7,
        email="ops@wow.idv.tw",
        display_name="Ops",
        role=role,
        permissions=permissions_for(role),
    )
    return TestClient(app, headers=ORIGIN), service, promos, audits, storage


def fields(title="房東免費刊登", **overrides) -> PromoFields:
    values = dict(title=title, link_url="/landlord", enabled=True, starts_at=None, ends_at=None)
    values.update(overrides)
    return PromoFields(**values)


def upload(client, payload: dict, image: bytes | None = None, content_type="image/png", *, with_image=True):
    if not with_image:
        # 只送 payload 也要是 multipart（前端用 FormData）。
        return client.post("/api/admin/promos", files={"payload": (None, json.dumps(payload))})
    return client.post(
        "/api/admin/promos",
        data={"payload": json.dumps(payload)},
        files={"image": ("slide.png", image if image is not None else png_bytes(), content_type)},
    )


# ---- service ----


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("/landlord", "/landlord"),
        ("  https://wow.idv.tw/x ", "https://wow.idv.tw/x"),
        ("", None),
        (None, None),
    ],
)
def test_validate_link_accepts_site_paths_and_http(value, expected):
    assert validate_link(value) == expected


@pytest.mark.parametrize("value", ["javascript:alert(1)", "//evil.example", "ftp://x", "landlord"])
def test_validate_link_rejects_unsafe_values(value):
    with pytest.raises(PromoValidationError):
        validate_link(value)


def test_create_stores_image_and_appends_to_the_end():
    _, service, promos, audits, storage = build()

    first = service.create(fields("一"), png_bytes(), "image/png", actor_admin_id=7)
    second = service.create(fields("二"), png_bytes(), "image/png", actor_admin_id=7)

    assert [first.sort_order, second.sort_order] == [0, 1]
    assert first.storage_key.startswith("promo/") and first.storage_key.endswith(".png")
    assert set(storage.objects) == {first.storage_key, second.storage_key}
    assert audits.actions() == ["admin.promo.create", "admin.promo.create"]


def test_create_rejects_mismatched_image_without_writing_storage():
    _, service, _, _, storage = build()

    with pytest.raises(PromoValidationError):
        service.create(fields(), png_bytes(), "image/jpeg", actor_admin_id=7)
    with pytest.raises(PromoValidationError):
        service.create(fields(), b"not an image", "image/png", actor_admin_id=7)

    assert storage.objects == {}


def test_create_removes_uploaded_image_when_database_fails():
    _, service, promos, _, storage = build()
    promos.fail_on_add = True

    with pytest.raises(RuntimeError):
        service.create(fields(), png_bytes(), "image/png", actor_admin_id=7)

    assert storage.objects == {}


def test_list_active_respects_enabled_flag_and_period():
    _, service, *_ = build()
    service.create(fields("常駐"), png_bytes(), "image/png", actor_admin_id=7)
    service.create(fields("停用", enabled=False), png_bytes(), "image/png", actor_admin_id=7)
    service.create(
        fields("未開始", starts_at=NOW + timedelta(days=1)), png_bytes(), "image/png", actor_admin_id=7
    )
    service.create(
        fields("已結束", ends_at=NOW - timedelta(seconds=1)), png_bytes(), "image/png", actor_admin_id=7
    )

    assert [slide.title for slide in service.list_active(NOW)] == ["常駐"]


def test_period_must_end_after_start():
    _, service, *_ = build()

    with pytest.raises(PromoValidationError):
        service.create(
            fields(starts_at=NOW, ends_at=NOW), png_bytes(), "image/png", actor_admin_id=7
        )


def test_move_swaps_neighbours_and_ignores_edges():
    _, service, *_ = build()
    for title in ("一", "二", "三"):
        service.create(fields(title), png_bytes(), "image/png", actor_admin_id=7)

    assert [s.title for s in service.move(3, -1, actor_admin_id=7)] == ["一", "三", "二"]
    assert [s.title for s in service.move(1, -1, actor_admin_id=7)] == ["一", "三", "二"]


def test_delete_removes_row_and_image():
    _, service, promos, audits, storage = build()
    slide = service.create(fields(), png_bytes(), "image/png", actor_admin_id=7)

    service.delete(slide.promo_id, actor_admin_id=7)

    assert promos.rows == [] and storage.objects == {}
    assert audits.actions()[-1] == "admin.promo.delete"


# ---- API ----


def test_public_list_only_returns_active_slides():
    client, service, *_ = build()
    service.create(fields("常駐"), png_bytes(), "image/png", actor_admin_id=7)
    service.create(fields("停用", enabled=False), png_bytes(), "image/png", actor_admin_id=7)

    response = client.get("/api/promos")

    assert response.status_code == 200
    slides = response.json()["slides"]
    assert [slide["title"] for slide in slides] == ["常駐"]
    assert set(slides[0]) == {"id", "title", "image_url", "description", "link_url"}
    assert slides[0]["image_url"].startswith("http://s3.test/rental-images/promo/")


def test_admin_api_requires_promo_permission():
    client, *_ = build(role=Role.REVIEWER)

    assert client.get("/api/admin/promos").status_code == 403
    assert upload(client, {"title": "x"}).status_code == 403


def test_admin_create_update_move_and_delete_round_trip():
    client, _, promos, audits, storage = build()

    created = upload(client, {"title": "房東免費刊登", "link_url": "/landlord"})
    assert created.status_code == 200, created.text
    upload(client, {"title": "AI 助手"})
    promo_id = created.json()["id"]

    patched = client.patch(f"/api/admin/promos/{promo_id}", json={"enabled": False, "link_url": None})
    assert patched.status_code == 200
    assert patched.json()["enabled"] is False and patched.json()["link_url"] is None

    moved = client.post(f"/api/admin/promos/{promo_id}/move", json={"direction": "down"})
    assert [slide["title"] for slide in moved.json()["slides"]] == ["AI 助手", "房東免費刊登"]

    assert client.delete(f"/api/admin/promos/{promo_id}").status_code == 204
    assert [row.title for row in promos.rows] == ["AI 助手"]
    assert len(storage.objects) == 1
    assert audits.actions() == [
        "admin.promo.create",
        "admin.promo.create",
        "admin.promo.update",
        "admin.promo.reorder",
        "admin.promo.delete",
    ]


def test_admin_create_reports_invalid_input():
    client, *_ = build()

    assert upload(client, {"title": "x" * 101}).status_code == 422
    assert upload(client, {"title": "x", "link_url": "javascript:alert(1)"}).status_code == 422
    assert upload(client, {"title": "x"}, image=b"nope").status_code == 422


def test_admin_update_unknown_slide_returns_404():
    client, *_ = build()

    assert client.patch("/api/admin/promos/99", json={"enabled": True}).status_code == 404
    assert client.delete("/api/admin/promos/99").status_code == 404


# ---- 只填網址（抓分享預覽）----


def gif_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buffer, format="GIF")
    return buffer.getvalue()


def link_fields(**overrides) -> PromoFields:
    return fields(**{"title": "", "link_url": "https://partner.example/sale", **overrides})


def test_link_only_stores_the_preview_image_and_title():
    previews = FakePreviews()
    previews.preview = LinkPreview(title="雙十一特賣", description="全館八折", image=png_bytes())
    _, service, _, audits, storage = build(previews=previews)

    slide = service.create(link_fields(), None, None, actor_admin_id=7)

    assert previews.urls == ["https://partner.example/sale"]
    assert slide.title == "雙十一特賣" and slide.description == "全館八折"
    assert slide.storage_key in storage.objects and slide.storage_key.endswith(".png")
    assert audits.details()[-1]["source"] == "link_preview"


def test_link_only_keeps_admin_title_over_the_site_title():
    previews = FakePreviews()
    previews.preview = LinkPreview(title="網站標題", description=None, image=None)
    _, service, *_ = build(previews=previews)

    slide = service.create(link_fields(title="  我們的標題 "), None, None, actor_admin_id=7)

    assert slide.title == "我們的標題"


def test_link_only_without_image_becomes_a_text_card():
    _, service, _, audits, storage = build()

    slide = service.create(link_fields(), None, None, actor_admin_id=7)

    # 網站沒有標題時用網域名稱。
    assert slide.title == "partner.example"
    assert slide.storage_key is None and storage.objects == {}
    assert service.image_url(slide) is None
    assert audits.details()[-1]["source"] == "text"


def test_link_only_converts_other_formats_and_falls_back_on_broken_images():
    previews = FakePreviews()
    previews.preview = LinkPreview(title="t", description=None, image=gif_bytes())
    _, service, _, _, storage = build(previews=previews)

    converted = service.create(link_fields(), None, None, actor_admin_id=7)
    assert converted.storage_key.endswith(".webp")
    assert Image.open(io.BytesIO(storage.objects[converted.storage_key])).format == "WEBP"

    previews.preview = LinkPreview(title="t", description=None, image=b"<html>not an image")
    broken = service.create(link_fields(), None, None, actor_admin_id=7)
    assert broken.storage_key is None


@pytest.mark.parametrize("link_url", [None, "/landlord"])
def test_link_only_requires_an_external_url(link_url):
    previews = FakePreviews()
    _, service, *_ = build(previews=previews)

    with pytest.raises(PromoValidationError):
        service.create(fields(title="", link_url=link_url), None, None, actor_admin_id=7)
    assert previews.urls == []


def test_link_only_reports_unreachable_sites():
    previews = FakePreviews()
    previews.error = LinkPreviewError("網站回應 404")
    _, service, promos, *_ = build(previews=previews)

    with pytest.raises(PromoValidationError, match="404"):
        service.create(link_fields(), None, None, actor_admin_id=7)
    assert promos.rows == []


def test_upload_title_is_optional():
    _, service, *_ = build()

    slide = service.create(fields(title="  "), png_bytes(), "image/png", actor_admin_id=7)
    assert slide.title == ""

    updated = service.update(slide.promo_id, {"title": "  補上標題 "}, actor_admin_id=7)
    assert updated.title == "補上標題"
    assert service.update(slide.promo_id, {"title": ""}, actor_admin_id=7).title == ""


def test_admin_api_accepts_empty_title():
    client, *_ = build()

    created = upload(client, {"title": ""})
    assert created.status_code == 200, created.text
    assert created.json()["title"] == ""

    patched = client.patch(f"/api/admin/promos/{created.json()['id']}", json={"title": ""})
    assert patched.status_code == 200


def test_admin_create_without_image_uses_link_preview():
    previews = FakePreviews()
    previews.preview = LinkPreview(title="合作夥伴", description="說明", image=None)
    client, *_ = build(previews=previews)

    response = upload(client, {"link_url": "https://partner.example"}, with_image=False)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["title"] == "合作夥伴" and body["image_url"] is None
    assert body["description"] == "說明"

    public = client.get("/api/promos").json()["slides"]
    assert public[0]["image_url"] is None and public[0]["description"] == "說明"
