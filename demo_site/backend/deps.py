from collections.abc import Generator

from fastapi import Depends
from sqlalchemy.orm import Session

from backend.db.session import SessionLocal
from backend.db.unit_of_work import SqlAlchemyUnitOfWork
from backend.repositories.house_repository import HouseRepository
from backend.services.house_service import HouseService


def get_session() -> Generator[Session, None, None]:
    """每個請求一個 Session。

    刻意宣告為同步函式：FastAPI 會在 threadpool 中執行它，與同步的路由函式
    一致，因此同步的 SQLAlchemy Session 不會在 event loop 上開啟與關閉。
    """
    with SessionLocal() as session:
        yield session


def get_house_service(session: Session = Depends(get_session)) -> HouseService:
    return HouseService(HouseRepository(session), SqlAlchemyUnitOfWork(session))


def get_house_repository(session: Session = Depends(get_session)) -> HouseRepository:
    return HouseRepository(session)
