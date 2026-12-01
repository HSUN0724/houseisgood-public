"""ORM 模型集合。

匯入所有模型，確保 ``backend.persistence.db.base.Base.metadata`` 包含完整的資料表定義——
Alembic 的 autogenerate 以它為比對基準（見 `alembic/env.py`）。
"""

from backend.models.admin import AdminAuditLog, AdminSession, AdminUser

from backend.models.admin_job import (
    AdminJob,
    AdminJobDefinition,
    AdminJobNotification,
    AdminJobSchedule,
    AdminWorker,
)

from backend.models.house import (
    House,
    HouseFacility,
    HouseFeature,
    HouseImage,
    HouseKind,
    LandlordListing,
    HouseStop,
    HouseText,
    MrtStation,
)

from backend.models.detection import DetectionRun, ImageDetection

from backend.models.district import DistrictBoundary

from backend.models.analytics import (
    ListingImageDetection,
    ListingInference,
    ListingTransit,
)

from backend.models.interaction import (
    Conversation,
    ConversationMessage,
    Favorite,
)

from backend.models.photo_feature import ListingPhotoFeature

from backend.models.place import Place

from backend.models.promo import PromoSlide

from backend.models.nimby import Nimby

from backend.models.renovation import ListingRenovation

from backend.models.source import Feature, Listing, SourceListing

from backend.models.user import (
    EmailVerification,
    PasswordResetToken,
    User,
    UserSession,
)

__all__ = [
    "AdminAuditLog",
    "AdminJob",
    "AdminJobDefinition",
    "AdminJobNotification",
    "AdminJobSchedule",
    "AdminSession",
    "AdminUser",
    "AdminWorker",
    "Conversation",
    "ConversationMessage",
    "DetectionRun",
    "DistrictBoundary",
    "Favorite",
    "Feature",
    "House",
    "HouseFacility",
    "HouseFeature",
    "HouseImage",
    "HouseKind",
    "LandlordListing",
    "HouseStop",
    "HouseText",
    "ImageDetection",
    "Listing",
    "ListingImageDetection",
    "ListingInference",
    "ListingPhotoFeature",
    "ListingRenovation",
    "ListingTransit",
    "MrtStation",
    "Nimby",
    "Place",
    "PromoSlide",
    "SourceListing",
    "EmailVerification",
    "PasswordResetToken",
    "User",
    "UserSession",
]
