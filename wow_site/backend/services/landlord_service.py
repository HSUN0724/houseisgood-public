"""房東自刊與刊登狀態管理；分析與刊登分開。"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

import structlog
from sqlalchemy.exc import IntegrityError

from backend.config.settings import settings
from backend.detection.labels.house_zh import HOUSE_ZH
from backend.detection.mapping import aggregate_tags
from backend.landlord import evidence as rules
from backend.landlord.errors import LandlordError, require_landlord_enabled
from backend.persistence.db.transaction import Transactional
from backend.services.landlord_photo_service import LandlordPhotoService, validate_image  # noqa: F401（向後相容 re-export）
from backend.schemas.landlord import (
    LANDLORD_LIVING_CATEGORY, LANDLORD_LIVING_NOTES_CATEGORY, LANDLORD_TRANSIT_CATEGORY,
    LISTING_FACILITIES, LIVING_AMENITIES,
    LandlordDetail, LandlordForm, LandlordSummary, NearbyTransit,
    REVIEW_FACILITIES, EquipmentReview, EquipmentReviewForm,
)
from backend.schemas.search import city_of

logger = structlog.get_logger("landlord")

# 向後相容：錯誤型別、功能開關與照片驗證已搬到各自的模組。
__all__ = ["LandlordError", "LandlordService", "SaveResult", "require_landlord_enabled", "validate_image"]


@dataclass(slots=True)
class _SaveState:
    """`save()` 與 `@Transactional()` 之間的必要通訊；只在單次請求內使用。"""

    uploaded: list[str] = field(default_factory=list)
    committing: bool = False


@dataclass(frozen=True, slots=True)
class SaveResult:
    """一次儲存的結果；背景分析需要的照片清單不再掛在 service 上。"""

    house_id: int
    detail: LandlordDetail
    detection_snapshot: tuple[str, ...] | None = None


class LandlordService:
    def __init__(self, repository, uow, storage, detections=None):
        self.repository, self.uow, self.storage = repository, uow, storage
        self.photos = LandlordPhotoService(storage)
        # 影像證據的查詢在 DetectionRepository；未注入時視為沒有辨識資料。
        self.detections = detections

    def detail(self, row) -> LandlordDetail:
        house, feature = row.house, row.house.feature
        from backend.schemas.landlord import landlord_terms
        terms = landlord_terms(house)
        tags = {item.tag for item in house.facilities if item.source == "listing"}
        living = {item.line_text for item in house.texts if item.category == LANDLORD_LIVING_CATEGORY}
        return LandlordDetail(
            house_id=row.house_id, status=row.status, analysis_status=row.analysis_status,
            form=LandlordForm(
                **{**terms.model_dump(), "rent_includes": terms.rent_includes or ["無"]},
                request_key=row.request_key, title=house.title, kind=house.kind,
                district=feature.district,
                address=house.full_address.removeprefix(
                    f"{city_of(feature.district)}{feature.district}"
                ),
                floor=feature.current_floor_start, total_floor=feature.total_floor,
                area_ping=feature.area_ping, bedrooms=feature.bedrooms,
                living_rooms=feature.living_rooms, bathrooms=feature.bathrooms,
                # 表單仍使用勾選；未知值回填為未勾選，儲存時仍保留 NULL 語意。
                balcony_count=feature.balcony_count, has_elevator=bool(feature.has_elevator),
                rent=house.rent, deposit=row.deposit, management_fee=row.management_fee,
                rental_period_months=feature.rental_period_months,
                facilities=[key for key, tag in LISTING_FACILITIES.items() if tag in tags],
                cooking_allowed=feature.cooking_allowed, pet_allowed=feature.pet_allowed,
                rental_subsidy=row.rental_subsidy, description=house.description,
                additional_notes=row.additional_notes,
                contact_name=row.contact_name, contact_phone=row.contact_phone,
                contact_role=row.contact_role, contact_hours=row.contact_hours,
                living_amenities=[key for key, name in LIVING_AMENITIES.items() if name in living],
                living_notes=next((item.line_text for item in house.texts if item.category == LANDLORD_LIVING_NOTES_CATEGORY), ""),
                nearby_transit=[NearbyTransit.model_validate_json(item.line_text)
                                for item in sorted(house.texts, key=lambda item: item.sort_order)
                                if item.category == LANDLORD_TRANSIT_CATEGORY],
                image_order=[f"existing:{image.sort_order}" for image in house.images],
            ),
            images=[{"sort_order": image.sort_order, "url": self.storage.url(image.storage_key)} for image in house.images],
            created_at=row.created_at, updated_at=row.updated_at,
        )

    def owned(self, user_id: int, house_id: int, *, lock: bool = False):
        require_landlord_enabled()
        row = self.repository.owned_listing(user_id, house_id, lock=lock)
        if row is None:
            raise LandlordError("找不到自己的房源。", 404)
        return row

    def list(self, user_id: int):
        require_landlord_enabled()
        return {"items": [LandlordSummary(
            house_id=row.house_id, status=row.status, analysis_status=row.analysis_status,
            form={"title": row.house.title, "district": row.house.feature.district, "rent": row.house.rent},
            images=[{"sort_order": image.sort_order, "url": self.storage.url(image.storage_key)} for image in row.house.images],
        ) for row in self.repository.owned_listings(user_id)]}

    def environment_analysis(self, user_id: int, house_id: int):
        from backend.services.landlord_environment_service import public_result
        row = self.owned(user_id, house_id)
        keys = [image.storage_key for image in row.house.images if image.media_type == "photo"]
        data = self.repository.environment_data(house_id) if settings.landlord_environment_enabled else {}
        return public_result(row, data, keys, self.storage)

    def get(self, user_id: int, house_id: int):
        return self.detail(self.owned(user_id, house_id))

    def save(self, user_id: int, form: LandlordForm, uploads: list[tuple[bytes, str]], house_id: int | None = None,
             *, check_request=None, expected_version: str | None = None):
        require_landlord_enabled()
        state = _SaveState()
        try:
            return self._save(
                user_id, form, uploads, house_id,
                state=state,
                check_request=check_request or (lambda: None),
                expected_version=expected_version,
            )
        except Exception as error:
            # 交易由 @Transactional 回滾；commit 連線中斷時無法確定 DB 是否已提交，
            # 保留照片，避免刪掉已被引用的檔案。其他失敗只清理本次新 key，
            # 不刪除原有圖片或其他來源資料。
            if not state.committing:
                self.photos.discard(state.uploaded)
            if isinstance(error, LandlordError):
                raise
            if isinstance(error, IntegrityError):
                raise LandlordError("資料已變更或刊登請求重複，請重新載入我的房源。", 409) from error
            logger.exception("房東房源儲存失敗")
            raise LandlordError("房源儲存失敗，尚未完成刊登，請稍後重試。", 503) from error

    @Transactional()
    def _save(self, user_id: int, form: LandlordForm, uploads: list[tuple[bytes, str]], house_id: int | None,
              *, state: _SaveState, check_request, expected_version: str | None):
        check_request()
        if not self.repository.begin_landlord_save(user_id, form.request_key):
            raise LandlordError("這筆儲存仍在處理，請稍候再查看我的房源，勿重複上傳。", 409)
        # 編輯必須先驗證所屬；未授權的圖片內容不會送進物件儲存。
        row = self.owned(user_id, house_id, lock=True) if house_id is not None else None
        if row is None and (previous := self.repository.owned_request(user_id, form.request_key)):
            return SaveResult(previous.house_id, self.detail(previous))
        if row and form.request_key != row.request_key:
            raise LandlordError("刊登識別碼不符，請重新載入房源。")
        if row and expected_version is not None:
            try:
                current = datetime.fromisoformat(expected_version.replace("Z", "+00:00")) == row.updated_at
            except ValueError:
                current = False
            if not current:
                raise LandlordError("房源已變更或上次儲存已完成，請重新開啟編輯確認結果，勿重複上傳。", 409)
        extensions = self.photos.validate(uploads)
        existing = {f"existing:{image.sort_order}": {"storage_key": image.storage_key, "url": image.url}
                    for image in row.house.images} if row else {}
        new_tokens = {f"new:{index}" for index in range(len(uploads))}
        requested_new = {token for token in form.image_order if token.startswith("new:")}
        if requested_new != new_tokens or any(token not in existing and token not in new_tokens for token in form.image_order):
            raise LandlordError("照片順序與上傳內容不符，或含有不屬於此房源的照片。")
        # 所有新圖先整批審核，通過後才建立房源或進行任何物件寫入。
        # 新增、編輯與分批補圖都經過此入口；舊圖與純文字／排序編輯不重審。
        check_request()
        self.photos.review(uploads, form.image_order)
        check_request()
        if row is None:
            row = self.repository.new_landlord_listing(user_id, form)
        images = dict(existing)
        for index, image in enumerate(
            self.photos.store(row.house_id, uploads, extensions, check_request, state.uploaded)
        ):
            images[f"new:{index}"] = image
        ordered_images = [images[token] for token in form.image_order]
        old_keys = {image["storage_key"] for image in existing.values()}
        new_keys = {image["storage_key"] for image in ordered_images}
        self.repository.update_landlord_fields(row, form)
        self.repository.replace_landlord_images(row, ordered_images)
        if old_keys - new_keys:
            # 被移除照片的證據已失效；清掉舊彙整，不把未知狀態寫成「沒有設備」。
            self.repository.clear_landlord_vision(row)
        if old_keys != new_keys:
            row.analysis_status = "pending"
            row.analysis_run_id = None
        result = self.detail(row)
        check_request()
        # 交易由 @Transactional 提交；旗標讓外層在 commit 失敗時保留檔案。
        state.committing = True
        # 僅在交易成功後提供背景工作參數，不改變公開 API 資料格式。
        snapshot = tuple(sorted(new_keys)) if old_keys != new_keys else None
        return SaveResult(row.house_id, result, snapshot)

    def _equipment_review(self, row):
        images = [image for image in row.house.images if image.media_type == "photo"]
        keys = {image.storage_key for image in images}
        raw_listing = sorted({item.tag for item in row.house.facilities if item.source == "listing"})
        listing = set()
        for tag in raw_listing:
            if re.fullmatch(r"[0-9]+陽台", tag):
                listing.add("陽台")
            elif tag == "桌椅":
                listing.update(["桌子", "椅子"])
            elif tag in REVIEW_FACILITIES:
                listing.add(tag)
        records = self.detections.landlord_detection_rows(row) if self.detections else []
        runs = rules.group_by_run(records)
        complete = rules.complete_runs(row, runs)
        run_id = row.analysis_run_id
        message = None
        if run_id is None and row.analysis_status == "done":
            # 舊房源沒有 run 關聯時，只採用唯一且完整的同一個 run，不混用結果。
            if len(complete) == 1:
                run_id = complete[0]
            else:
                message = "目前無法唯一確認這批照片的辨識結果，仍可手動確認設備。"
        records = runs.get(run_id, [])
        by_key = {d.storage_key: d for d, _ in records}
        if (row.analysis_status == "done" and run_id is not None
                and rules.done_keys(records) != keys):
            message = "目前照片的辨識結果不完整，仍可手動確認設備。"
        detected = [tag for tag, _ in aggregate_tags(
            (d.detections for d, _ in records if d.status == "done"),
            records[0][1] if records else None,
        )]
        def digest(value):
            return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        evidence_snapshot = rules.equipment_evidence_snapshot(row, run_id, records)
        # 同一份證據的兩個確認表單也不能靜默覆蓋彼此。
        snapshot = digest([evidence_snapshot, row.confirmed_facilities, row.confirmation_snapshot])
        review_status = rules.review_status(row, run_id, records)
        result = EquipmentReview(
            house_id=row.house_id, analysis_status=row.analysis_status,
            analysis_enabled=settings.detection_enabled, analysis_run_id=run_id,
            options=list(REVIEW_FACILITIES), listing_facilities=sorted(listing),
            detected_facilities=detected, confirmed_facilities=row.confirmed_facilities,
            review_status=review_status, snapshot=snapshot, message=message,
            images=[{
                "sort_order": image.sort_order, "url": self.storage.url(image.storage_key),
                "status": by_key[image.storage_key].status if image.storage_key in by_key else "pending",
                "detections": [{"label": HOUSE_ZH.get(d["label"], d["label"]),
                                "confidence": d["conf"], "box": d["box"]}
                               for d in by_key[image.storage_key].detections]
                              if image.storage_key in by_key and by_key[image.storage_key].status == "done" else [],
            } for image in images],
        )
        return result, evidence_snapshot

    def equipment_review(self, user_id: int, house_id: int):
        return self._equipment_review(self.owned(user_id, house_id))[0]

    def save_equipment_review(self, user_id: int, house_id: int, form: EquipmentReviewForm):
        try:
            return self._save_equipment_review(user_id, house_id, form)
        except LandlordError:
            raise
        except Exception as error:
            logger.exception("房東設備確認儲存失敗")
            raise LandlordError("設備確認儲存失敗，請稍後重試。", 503) from error

    @Transactional()
    def _save_equipment_review(self, user_id: int, house_id: int, form: EquipmentReviewForm):
        row = self.owned(user_id, house_id, lock=True)
        current, evidence_snapshot = self._equipment_review(row)
        if form.snapshot != current.snapshot:
            raise LandlordError("照片、設備或辨識結果已更新，請重新讀取後再確認。", 409)
        row.confirmed_facilities = list(form.facilities)
        row.confirmation_snapshot = evidence_snapshot
        row.updated_at = datetime.now(timezone.utc)
        return self._equipment_review(row)[0]

    def publish(self, user_id: int, house_id: int):
        return self._publication(user_id, house_id, published=True)

    def withdraw(self, user_id: int, house_id: int):
        return self._publication(user_id, house_id, published=False)

    def _publication(self, user_id: int, house_id: int, *, published: bool):
        try:
            return self._set_publication(user_id, house_id, published=published)
        except LandlordError:
            raise
        except Exception as error:
            logger.exception("房東房源刊登狀態更新失敗")
            raise LandlordError("刊登狀態更新失敗，請稍後重試。", 503) from error

    @Transactional()
    def _set_publication(self, user_id: int, house_id: int, *, published: bool):
        row = self.owned(user_id, house_id, lock=True)
        if published:
            self.repository.publish_landlord_listing(row)
        else:
            self.repository.withdraw_landlord_listing(row)
        return self.detail(row)
