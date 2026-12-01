from collections.abc import Generator
from functools import lru_cache

from fastapi import Depends
from sqlalchemy.orm import Session

from backend.config.settings import settings
from backend.persistence.db.session import SessionLocal
from backend.persistence.db.unit_of_work import SqlAlchemyUnitOfWork
from backend.persistence.mail.base import MailSender
from backend.persistence.mail.smtp import SmtpMailSender
from backend.persistence.storage.base import ObjectStorage
from backend.persistence.storage.seaweedfs import create_seaweedfs_storage
from backend.integrations.link_preview import LinkPreviewFetcher
from backend.repositories.admin_dashboard_repository import AdminDashboardRepository
from backend.repositories.admin_job_definition_repository import (
    AdminJobDefinitionRepository,
)
from backend.repositories.admin_job_notification_repository import (
    AdminJobNotificationRepository,
)
from backend.repositories.admin_job_repository import AdminJobRepository
from backend.repositories.admin_repository import (
    AdminAuditRepository,
    AdminSessionRepository,
    AdminUserRepository,
)
from backend.repositories.email_verification_repository import (
    EmailVerificationRepository,
)
from backend.repositories.conversation_repository import ConversationRepository
from backend.repositories.detection_repository import DetectionRepository
from backend.repositories.favorite_repository import FavoriteRepository
from backend.repositories.landlord_repository import LandlordRepository
from backend.repositories.listing_repository import ListingRepository
from backend.repositories.nimby_repository import NimbyRepository
from backend.repositories.password_reset_repository import (
    PasswordResetRepository,
)
from backend.repositories.place_repository import PlaceRepository
from backend.repositories.promo_repository import PromoRepository
from backend.repositories.session_repository import SessionRepository
from backend.repositories.user_repository import UserRepository
from backend.services.admin_account_service import AdminAccountService
from backend.services.admin_audit_service import AdminAuditService
from backend.services.admin_auth_service import AdminAuthService
from backend.services.admin_dashboard_service import AdminDashboardService
from backend.services.admin_job_service import AdminJobService
from backend.services.auth_service import AuthService
from backend.services.detection_service import DetectionService
from backend.services.assistant_service import AssistantService
from backend.services.favorite_service import FavoriteService
from backend.services.landlord_service import LandlordService
from backend.services.listing_service import ListingService
from backend.services.nearby_service import PlaceNearbyService
from backend.services.nimby_service import NimbyService
from backend.services.promo_service import PromoService
from backend.services.search_service import SearchService


def get_session() -> Generator[Session, None, None]:
    """每個請求一個 Session。

    刻意宣告為同步函式：FastAPI 會在 threadpool 中執行它，與同步的路由函式
    一致，因此同步的 SQLAlchemy Session 不會在 event loop 上開啟與關閉。
    """
    with SessionLocal() as session:
        yield session


@lru_cache
def get_object_storage() -> ObjectStorage:
    """物件儲存（SeaweedFS），整個行程共用一個 client。

    boto3 client 建立時不連線，因此未設定或連不到 SeaweedFS 時服務仍可啟動，
    真正存取圖片時才失敗（見 docs/design/storage.md）。
    """
    return create_seaweedfs_storage(settings)


def get_landlord_repository(session: Session = Depends(get_session)) -> LandlordRepository:
    return LandlordRepository(session)


def get_detection_repository(
    session: Session = Depends(get_session),
) -> DetectionRepository:
    return DetectionRepository(session)


def get_landlord_service(
    repository: LandlordRepository = Depends(get_landlord_repository),
    session: Session = Depends(get_session),
    storage: ObjectStorage = Depends(get_object_storage),
) -> LandlordService:
    return LandlordService(
        repository,
        SqlAlchemyUnitOfWork(session),
        storage,
        detections=DetectionRepository(session),
    )


def get_listing_repository(
    session: Session = Depends(get_session),
) -> ListingRepository:
    return ListingRepository(session)


def get_listing_service(
    repository: ListingRepository = Depends(get_listing_repository),
    detections: DetectionRepository = Depends(get_detection_repository),
) -> ListingService:
    return ListingService(repository, detections)


def get_search_service(
    repository: ListingRepository = Depends(get_listing_repository),
    listings: ListingService = Depends(get_listing_service),
) -> SearchService:
    return SearchService(repository, listings)


def get_favorite_service(
    session: Session = Depends(get_session),
    listings: ListingRepository = Depends(get_listing_repository),
    cards: ListingService = Depends(get_listing_service),
) -> FavoriteService:
    return FavoriteService(FavoriteRepository(session), listings, cards)


def get_nimby_repository(
    session: Session = Depends(get_session),
) -> NimbyRepository:
    return NimbyRepository(session)


def get_nimby_service(
    repository: NimbyRepository = Depends(get_nimby_repository),
    listings: ListingRepository = Depends(get_listing_repository),
) -> NimbyService:
    return NimbyService(repository, listings)


def get_place_repository(
    session: Session = Depends(get_session),
) -> PlaceRepository:
    return PlaceRepository(session)


def get_place_nearby_service(
    repository: PlaceRepository = Depends(get_place_repository),
    listings: ListingRepository = Depends(get_listing_repository),
) -> PlaceNearbyService:
    return PlaceNearbyService(repository, listings)


def get_assistant_service(
    session: Session = Depends(get_session),
    search: SearchService = Depends(get_search_service),
    listings: ListingService = Depends(get_listing_service),
    nimby: NimbyService = Depends(get_nimby_service),
    place_nearby: PlaceNearbyService = Depends(get_place_nearby_service),
) -> AssistantService:
    return AssistantService(
        ConversationRepository(session), search, listings, nimby, place_nearby
    )


def get_detection_service(
    repo: DetectionRepository = Depends(get_detection_repository),
) -> DetectionService:
    return DetectionService(repo)


def get_mail_sender() -> MailSender:
    """提供使用目前設定的 SMTP 寄信工具。"""

    # 建立物件不會立即連線。
    # 呼叫寄信方法時才會連接 SMTP 伺服器。
    return SmtpMailSender(settings)


def get_auth_service(
    session: Session = Depends(get_session),
    mail_sender: MailSender = Depends(get_mail_sender),
) -> AuthService:
    """組裝會員功能需要的資料存取、寄信與交易工具。"""

    # 三個物件共用同一個 Session，
    # 才能把新增會員與消耗驗證資格放在同一筆交易。
    return AuthService(
        users=UserRepository(session),
        verifications=EmailVerificationRepository(session),
        sessions=SessionRepository(session),
        mail_sender=mail_sender,
        uow=SqlAlchemyUnitOfWork(session),
        settings=settings,
        password_resets=PasswordResetRepository(session),
    )


def get_admin_auth_service(
    session: Session = Depends(get_session),
) -> AdminAuthService:
    """組裝管理後台的登入流程。

    與會員登入共用同一個 Session，但使用獨立的資料表與 cookie。
    """

    return AdminAuthService(
        admins=AdminUserRepository(session),
        sessions=AdminSessionRepository(session),
        audits=AdminAuditRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        settings=settings,
    )


def get_admin_dashboard_service(
    session: Session = Depends(get_session),
) -> AdminDashboardService:
    """組裝儀表板。全部是唯讀查詢，不需要交易工具。"""

    return AdminDashboardService(
        AdminDashboardRepository(session),
        settings=settings,
    )


def get_admin_job_service(
    session: Session = Depends(get_session),
) -> AdminJobService:
    """批次任務：佇列、取消與排程（執行由 worker 負責）。"""

    return AdminJobService(
        AdminJobRepository(session),
        AdminJobDefinitionRepository(session),
        AdminJobNotificationRepository(session),
        AdminAuditRepository(session),
        SqlAlchemyUnitOfWork(session),
        settings=settings,
        mail=SmtpMailSender(settings),
    )


def get_admin_account_service(
    session: Session = Depends(get_session),
) -> AdminAccountService:
    """管理員帳號維護（CLI 與後台頁面共用同一套規則）。"""

    return AdminAccountService(
        admins=AdminUserRepository(session),
        sessions=AdminSessionRepository(session),
        audits=AdminAuditRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        settings=settings,
    )


def get_promo_service(
    session: Session = Depends(get_session),
    storage: ObjectStorage = Depends(get_object_storage),
) -> PromoService:
    """搜尋頁推廣輪播（前台讀取與後台維護共用）。"""

    return PromoService(
        PromoRepository(session),
        AdminAuditRepository(session),
        SqlAlchemyUnitOfWork(session),
        storage,
        LinkPreviewFetcher(),
    )


def get_admin_audit_service(
    session: Session = Depends(get_session),
) -> AdminAuditService:
    """稽核紀錄查詢（只讀）。"""

    return AdminAuditService(
        audits=AdminAuditRepository(session),
        admins=AdminUserRepository(session),
    )
