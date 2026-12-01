"""Unit of Work：交易邊界的抽象。

對應 Spring 的 ``PlatformTransactionManager`` 角色——交易的擁有者是
UoW，而不是 repository（repository 只負責資料存取，不持有交易語意）。

service 持有 ``UnitOfWork`` 而非具體的 ``Session``，因此 service 層不再
import SQLAlchemy，只依賴此處的 Protocol。
"""

from __future__ import annotations

from typing import Protocol


class UnitOfWork(Protocol):
    def commit(self) -> None: ...

    def rollback(self) -> None: ...


class SqlAlchemyUnitOfWork:
    """包住 SQLAlchemy Session 的 UoW 實作。"""

    def __init__(self, session):
        self._session = session

    def commit(self) -> None:
        self._session.commit()

    def rollback(self) -> None:
        self._session.rollback()
