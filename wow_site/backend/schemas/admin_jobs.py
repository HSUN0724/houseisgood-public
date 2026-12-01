"""管理後台「批次任務」API 的請求與回應模型。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field

JobStatus = Literal["pending", "running", "succeeded", "failed", "cancelled"]


class AdminRecurrence(BaseModel):
    """指定時間的排程；空陣列代表「不限制」。

    範圍與「時／分不可為空」由 service 用
    `backend/jobs/schedule.py` 的 :class:`Recurrence` 驗證（單一來源）。
    """

    months: list[int] = Field(default_factory=list)
    days: list[int] = Field(default_factory=list)
    hours: list[int] = Field(default_factory=list)
    minutes: list[int] = Field(default_factory=list)


class AdminJobScheduleInfo(BaseModel):
    """排程設定；沒有設定過時是「停用、預設間隔」。"""

    enabled: bool
    #: `interval`（每隔 N 分鐘）或 `calendar`（月／日／時／分）。
    kind: str
    every_minutes: int | None
    recurrence: AdminRecurrence | None
    next_run_at: datetime | None
    last_enqueued_at: datetime | None


class AdminJobInfo(BaseModel):
    """一次執行。"""

    id: int
    key: int
    #: 目錄裡的名稱；任務已從目錄移除時會退回 key。
    label: str
    status: JobStatus
    runner: str
    requested_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    duration_seconds: float | None
    exit_code: int | None
    message: str | None
    worker_id: str | None
    #: 這次執行實際使用的參數（排入時的快照）。
    params: dict[str, Any] = Field(default_factory=dict)
    #: 由哪一筆任務接續觸發；手動或排程為 None。
    triggered_by_job_id: int | None = None
    #: 接續鏈深度（0 = 手動／排程）。
    chain_depth: int = 0
    cancel_requested: bool
    #: 失敗通知的寄送結果：成功記時間、失敗記原因；沒寄（沒有收件人／冷卻中）為 None。
    alert_sent_at: datetime | None = None
    alert_error: str | None = None
    #: key 是否還在任務目錄裡（移除後仍看得到歷史紀錄）。
    known: bool


class AdminJobDetail(AdminJobInfo):
    """單筆任務加上輸出尾端。"""

    log_tail: str | None


class AdminJobDefinitionInfo(BaseModel):
    """任務目錄的一列。"""

    key: int
    label: str
    description: str
    #: `scripts/` 裡的模組路徑；後台新增任務時要帶。
    script: str
    #: 參數值；欄位與型別由腳本表頭決定。
    params: dict[str, Any] = Field(default_factory=dict)
    #: 表頭與資料庫不一致時的說明；有值就不能執行。
    params_error: str | None = None
    #: 實際會執行的指令（給畫面預覽用）。
    command: str = ""
    runner: str
    estimated_seconds: int
    timeout_seconds: int
    cancellable: bool
    danger: bool
    enabled: bool
    #: 覆寫失敗通知的冷卻分鐘數；None = 跟隨全域設定。
    alert_cooldown_minutes: int | None = None
    schedule: AdminJobScheduleInfo
    last_job: AdminJobInfo | None
    #: 前置任務；最多一個。None = 只能手動或排程觸發。
    trigger: AdminJobEdgeInfo | None = None
    #: 失敗通知收件人（每個任務各自一份）。
    notifications: list["AdminJobNotificationInfo"] = Field(default_factory=list)


class AdminBatchParamInfo(BaseModel):
    """腳本表頭宣告的一個參數。"""

    name: str
    label: str
    type: str
    default: Any | None = None
    required: bool = False
    min: float | None = None
    max: float | None = None
    choices: list[str] = Field(default_factory=list)
    help: str = ""


class AdminBatchInfo(BaseModel):
    """`scripts/` 底下一個帶表頭的批次模組。"""

    module: str
    label: str
    summary: str
    runner: str
    timeout_seconds: int
    estimated_seconds: int
    default_every_minutes: int
    danger: bool
    params: list[AdminBatchParamInfo] = Field(default_factory=list)


class AdminBatchProblemInfo(BaseModel):
    """表頭壞掉的檔案；後台要看得見，否則只會覺得「怎麼沒出現」。"""

    path: str
    message: str


class AdminBatchesResponse(BaseModel):
    batches: list[AdminBatchInfo]
    problems: list[AdminBatchProblemInfo] = Field(default_factory=list)


class AdminJobEdgeInfo(BaseModel):
    """一條前置邊：`key` 完成且符合 `condition` 時排入。"""

    key: int
    condition: Literal["success", "failure", "always"] = "success"




class AdminJobDefinitionCreateRequest(BaseModel):
    #: `job_key` 由資料庫序列配發，建立時不需要（也不能）指定。
    script: str = Field(min_length=1, max_length=120)
    #: 參數值；由 service 依腳本表頭驗證。
    params: dict[str, Any] = Field(default_factory=dict)
    label: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=500)
    estimated_seconds: int = Field(default=60, ge=0, le=86400)
    timeout_seconds: int = Field(default=600, ge=1, le=86400)
    default_every_minutes: int = Field(default=60, ge=1, le=1440)


class AdminJobDefinitionUpdateRequest(BaseModel):
    params: dict[str, Any] | None = None
    label: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    timeout_seconds: int | None = Field(default=None, ge=1, le=86400)
    default_every_minutes: int | None = Field(default=None, ge=1, le=1440)
    enabled: bool | None = None


class AdminWorkerInfo(BaseModel):
    """worker 心跳。

    `online` 由後端依 `admin_job_offline_seconds` 判斷，前端不再算一次。
    """

    worker_id: str
    runner: str
    hostname: str
    pid: int | None
    started_at: datetime
    last_seen_at: datetime
    online: bool
    seconds_since_seen: float


class AdminJobsResponse(BaseModel):
    generated_at: datetime
    jobs: list[AdminJobDefinitionInfo]
    recent: list[AdminJobInfo]
    workers: list[AdminWorkerInfo]
    offline_seconds: int
    #: SMTP 沒設定時畫面要提醒「通知不會寄出」。
    smtp_configured: bool = False
    #: 同一個任務的失敗通知冷卻分鐘數（0 = 每次都寄）。
    alert_cooldown_minutes: int = 0


class AdminJobScheduleUpdateRequest(BaseModel):
    """設定排程；`kind` 決定要帶哪一組欄位。

    為了相容，舊的 `{"enabled": true, "every_minutes": 5}` 仍然可用
    （`kind` 預設 `interval`）。
    """

    enabled: bool
    kind: Literal["interval", "calendar"] = "interval"
    every_minutes: int | None = Field(default=None, ge=1, le=1440)
    recurrence: AdminRecurrence | None = None


class AdminJobSchedulePreviewRequest(BaseModel):
    """存檔前的「下次執行」預覽。"""

    kind: Literal["interval", "calendar"] = "interval"
    every_minutes: int | None = Field(default=None, ge=1, le=1440)
    recurrence: AdminRecurrence | None = None
    count: int = Field(default=3, ge=1, le=10)


class AdminJobSchedulePreviewResponse(BaseModel):
    next_runs: list[datetime]
    #: 例如「這個組合永遠不會執行」；可以執行時為 `None`。
    warning: str | None


class AdminJobRunResponse(BaseModel):
    success: bool = True
    message: str
    job: AdminJobInfo


class AdminJobDefinitionDeleted(BaseModel):
    """刪除任務的結果。"""

    success: bool = True
    message: str


class AdminJobNotificationInfo(BaseModel):
    """任務的失敗通知收件人。"""

    email: str
    enabled: bool


class AdminJobNotificationCreateRequest(BaseModel):
    email: EmailStr


class AdminJobNotificationUpdateRequest(BaseModel):
    enabled: bool


class AdminJobNotificationTestRequest(BaseModel):
    """寄測試信；email 必須在該任務的通知清單裡。"""

    email: EmailStr


class AdminJobNotificationSettingsRequest(BaseModel):
    """任務的通知設定；`null` 代表跟隨全域冷卻時間。"""

    alert_cooldown_minutes: int | None = Field(default=None, ge=0, le=1440)


class AdminJobRunRequest(BaseModel):
    """立即執行時臨時覆寫的參數；只影響這一次。"""

    params: dict[str, Any] = Field(default_factory=dict)


class AdminJobTriggerRequest(BaseModel):
    """設定或清除某個任務的前置；`key=None` 表示沒有前置。"""

    key: int | None = None
    condition: Literal["success", "failure", "always"] = "success"
