"""任務失敗通知：內容組裝與冷卻。

冷卻（cooldown）的意思是「同一個任務寄過一次後，N 分鐘內即使再失敗也不再
寄」。沒有它，一個每 5 分鐘失敗一次的排程會在一小時內寄 12 封，很快就不會
有人看。冷卻以**任務**為單位，不同任務互不影響。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Protocol

from backend.jobs.definitions import JobDefinition
from backend.jobs.runner import JobOutcome

# 信件裡只放最後幾行，避免整份 log 灌爆信箱（也避免帶到太多資料）。
TAIL_LINES = 20


class AlertSender(Protocol):
    """寄信介面；`SmtpMailSender` 有實作，測試可以換成假的。"""

    def send(self, *, email: str, subject: str, body: str) -> None: ...


def build_failure_alert(
    *,
    definition: JobDefinition,
    outcome: JobOutcome,
    started_at: datetime | None,
    finished_at: datetime | None,
    base_url: str,
) -> tuple[str, str]:
    """回傳 (主旨, 內容)。"""

    subject = f"[WOW] 批次任務失敗：{definition.label}"

    def clock(value: datetime | None) -> str:
        return value.astimezone().strftime("%Y-%m-%d %H:%M:%S") if value else "—"

    tail = "\n".join((outcome.log_tail or "").splitlines()[-TAIL_LINES:]) or "（沒有輸出）"

    parameters = "、".join(f"{key}={value}" for key, value in (definition.params or {}).items())

    body = (
        f"任務：{definition.label}（{definition.key}）\n"
        f"腳本：{definition.script}\n"
        + (f"參數：{parameters}\n" if parameters else "")
        + f"執行機器：{definition.runner}\n"
        f"結果：{outcome.status}"
        + (f"（exit code {outcome.exit_code}）" if outcome.exit_code is not None else "")
        + "\n"
        f"原因：{outcome.message or '—'}\n"
        f"開始：{clock(started_at)}\n"
        f"結束：{clock(finished_at)}\n"
        "\n"
        f"最後 {TAIL_LINES} 行輸出：\n"
        f"{tail}\n"
        "\n"
        f"後台：{base_url.rstrip('/')}/admin/jobs\n"
    )
    return subject, body


def build_test_alert(
    *, definition: JobDefinition, base_url: str
) -> tuple[str, str]:
    """測試信：不經過任務執行，用來確認 SMTP 與收件人都正常。"""

    subject = f"[WOW] 測試通知：{definition.label}"
    body = (
        "這是一封測試信，用來確認批次任務的失敗通知設定正常。\n"
        "收到這封的代表 SMTP 與收件人都沒有問題；不需要做任何事。\n"
        "\n"
        f"任務：{definition.label}（{definition.key}）\n"
        f"後台：{base_url.rstrip('/')}/admin/jobs\n"
    )
    return subject, body


class AlertThrottle:
    """每個任務的冷卻計時器（存在行程記憶體，重啟後歸零）。

    只用來「避免洗版」，不是精確的稽核資料；重啟後多寄一封是可以接受的。
    冷卻分鐘數可以由任務覆寫（`minutes=None` 時用預設值）。
    """

    def __init__(self, minutes: int) -> None:
        self.default_minutes = max(minutes, 0)
        self._last: dict[str, datetime] = {}

    def should_send(
        self, job_key: int, now: datetime, minutes: int | None = None
    ) -> bool:
        window = timedelta(
            minutes=max(
                self.default_minutes if minutes is None else minutes, 0
            )
        )
        if window <= timedelta(0):
            return True
        last = self._last.get(job_key)
        return last is None or now - last >= window

    def mark(self, job_key: int, now: datetime) -> None:
        self._last[job_key] = now
