"""批次任務的錯誤型別；router 依型別轉成 HTTP 狀態。"""

from __future__ import annotations


class AdminJobError(Exception):
    """批次任務相關錯誤的基底。"""


class AdminJobNotFoundError(AdminJobError):
    """任務或任務定義不存在（404）。"""


class AdminJobConflictError(AdminJobError):
    """狀態不允許這個操作（409）：已在執行、已結束、無法取消。"""


class AdminJobValidationError(AdminJobError):
    """參數不合法（400）。"""
