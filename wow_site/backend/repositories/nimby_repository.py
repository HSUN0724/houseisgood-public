"""`wow.nimby` 的唯讀查詢。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.nimby import Nimby


class NimbyRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def all(self) -> list[Nimby]:
        """點位只有數百筆，一次讀完讓服務層自己算距離。"""
        return list(self.session.scalars(select(Nimby)))
