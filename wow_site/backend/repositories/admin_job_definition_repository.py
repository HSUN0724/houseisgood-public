"""任務目錄的資料存取：`wow.admin_job_definition` 與接續邊 `wow.admin_job_edge`。

只存「用哪個模組、什麼參數值、叫什麼名字」；可跑的模組、參數欄位與型別
由 `scripts/` 的表頭決定（`backend/jobs/batches.py`），這裡不處理指令字串。
"""

from __future__ import annotations

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from backend.models.admin_job import AdminJobDefinition, AdminJobEdge


class AdminJobDefinitionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_all(self) -> list[AdminJobDefinition]:
        return list(
            self.session.scalars(
                select(AdminJobDefinition).order_by(AdminJobDefinition.job_key)
            )
        )

    def get(self, job_key: int) -> AdminJobDefinition | None:
        return self.session.get(AdminJobDefinition, job_key)

    def create(
        self,
        *,
        script: str,
        params: dict,
        label: str,
        description: str,
        runner: str,
        estimated_seconds: int,
        timeout_seconds: int,
        default_every_minutes: int,
        danger: bool,
        created_by: int | None,
    ) -> int | None:
        """建立任務並回傳配發到的流水號；`job_key` 由資料庫序列產生。"""

        stmt = (
            pg_insert(AdminJobDefinition)
            .values(
                script=script,
                params=params,
                label=label,
                description=description,
                runner=runner,
                estimated_seconds=estimated_seconds,
                timeout_seconds=timeout_seconds,
                default_every_minutes=default_every_minutes,
                danger=danger,
                enabled=True,
                created_by=created_by,
                updated_by=created_by,
            )
            .returning(AdminJobDefinition.job_key)
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def set_alert_cooldown(self, job_key: int, minutes: int | None) -> bool:
        """設定任務的冷卻覆寫值；`None` = 清除（跟隨全域）。"""

        result = self.session.execute(
            update(AdminJobDefinition)
            .where(AdminJobDefinition.job_key == job_key)
            .values(alert_cooldown_minutes=minutes)
        )
        return bool(result.rowcount)

    def delete(self, job_key: int) -> bool:
        """刪除任務定義；歷史執行紀錄（`wow.admin_job`）不受影響。"""

        result = self.session.execute(
            delete(AdminJobDefinition).where(AdminJobDefinition.job_key == job_key)
        )
        return bool(result.rowcount)

    def update(
        self,
        job_key: int,
        *,
        params: dict | None = None,
        label: str | None = None,
        description: str | None = None,
        timeout_seconds: int | None = None,
        default_every_minutes: int | None = None,
        enabled: bool | None = None,
        updated_by: int | None,
    ) -> bool:
        """更新可調整的欄位；腳本與 `runner` 刻意不可改。"""

        values: dict = {"updated_by": updated_by}
        if params is not None:
            values["params"] = params
        if label is not None:
            values["label"] = label
        if description is not None:
            values["description"] = description
        if timeout_seconds is not None:
            values["timeout_seconds"] = timeout_seconds
        if default_every_minutes is not None:
            values["default_every_minutes"] = default_every_minutes
        if enabled is not None:
            values["enabled"] = enabled

        result = self.session.execute(
            update(AdminJobDefinition)
            .where(AdminJobDefinition.job_key == job_key)
            .values(**values)
        )
        return bool(result.rowcount)


    # ---- 前置任務 ----

    def list_edges(self) -> list[AdminJobEdge]:
        return list(
            self.session.scalars(
                select(AdminJobEdge).order_by(AdminJobEdge.from_key, AdminJobEdge.to_key)
            )
        )

    def next_of(self, job_key: int) -> list[AdminJobEdge]:
        """這個任務完成後會被觸發的後續（worker 用）。"""

        return list(
            self.session.scalars(
                select(AdminJobEdge)
                .where(AdminJobEdge.from_key == job_key)
                .order_by(AdminJobEdge.to_key)
            )
        )

    def trigger_of(self, job_key: int) -> AdminJobEdge | None:
        """這個任務的前置（最多一個）。"""

        return self.session.scalar(
            select(AdminJobEdge).where(AdminJobEdge.to_key == job_key)
        )

    def set_trigger(self, job_key: int, source: int | None, condition: str) -> None:
        """設定或清除前置；`source=None` 表示沒有前置。"""

        self.session.execute(
            delete(AdminJobEdge).where(AdminJobEdge.to_key == job_key)
        )
        if source is not None:
            self.session.execute(
                pg_insert(AdminJobEdge).values(
                    from_key=source, to_key=job_key, condition=condition
                )
            )
