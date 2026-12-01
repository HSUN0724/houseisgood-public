"""任務定義：資料庫的任務列 ＋ `scripts/` 的表頭 → 可執行的設定。

資料庫只決定「有哪些任務、叫什麼名字、參數值、多久跑一次」；
可執行的模組、參數欄位、`runner` 與逾時上限都來自腳本表頭
（`backend/jobs/batches.py`），部署才能改。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.jobs.batches import (
    BatchParamError,
    BatchSpec,
    params_argv,
    resolve_spec,
    validate_params,
)


@dataclass(frozen=True)
class JobDefinition:
    """一個可執行的任務（執行期物件，不對應單一資料表）。"""

    key: int
    label: str
    description: str
    #: `("-m", <module>)`；參數由 :func:`params_argv` 另外接上。
    argv: tuple[str, ...]
    script: str
    runner: str
    estimated_seconds: int
    timeout_seconds: int
    cancellable: bool
    danger: bool
    default_every_minutes: int
    enabled: bool
    #: 已驗證的參數值（含表頭預設值）。
    params: dict = field(default_factory=dict)
    #: 表頭與資料庫不一致時的說明；有值就不能執行，要回後台重存。
    params_error: str | None = None
    #: 解析過的表頭；worker 用它把參數展開成命令列。
    spec: BatchSpec | None = None
    #: 覆寫失敗通知的冷卻分鐘數；`None` = 跟隨全域設定。
    alert_cooldown_minutes: int | None = None

    def command(self) -> tuple[str, ...]:
        """完整的參數段（不含直譯器）。"""

        return (*self.argv, *params_argv(self.spec, self.params))


class ScriptMissingError(Exception):
    """資料庫指向的模組已不存在（通常是檔案被移除或拿掉表頭）。"""


def build_definition(row) -> JobDefinition:
    """把資料庫列轉成執行期物件；模組不存在時丟 :class:`ScriptMissingError`。

    `row` 只要有以下屬性即可（測試用假物件）：`job_key`、`script`、`label`、
    `description`、`runner`、`estimated_seconds`、`timeout_seconds`、
    `default_every_minutes`、`danger`、`enabled`、`params`。
    """

    spec = resolve_spec(row.script)
    if spec is None:
        raise ScriptMissingError(row.script)

    params: dict = {}
    params_error: str | None = None
    try:
        params = validate_params(spec, getattr(row, "params", None) or {})
    except BatchParamError as error:
        params_error = str(error)

    return JobDefinition(
        key=row.job_key,
        label=row.label,
        description=row.description,
        argv=("-m", spec.module),
        script=spec.module,
        runner=spec.runner,
        estimated_seconds=row.estimated_seconds,
        # 資料庫的值可以比上限小，但不能超過。
        timeout_seconds=min(row.timeout_seconds, spec.timeout_seconds),
        cancellable=True,
        danger=spec.danger,
        default_every_minutes=row.default_every_minutes,
        enabled=row.enabled,
        params=params,
        params_error=params_error,
        spec=spec,
        alert_cooldown_minutes=getattr(row, "alert_cooldown_minutes", None),
    )


def load_definitions(repository) -> dict[int, JobDefinition]:
    """讀出所有可執行的任務（含停用的，畫面要顯示並允許重新啟用）。

    模組已被移除的列會跳過——它跑不起來，顯示出來只會讓人誤按；
    參數與表頭不一致的列仍會留著，讓後台看得見並重新設定。
    """

    definitions: dict[int, JobDefinition] = {}
    for row in repository.list_all():
        try:
            definition = build_definition(row)
        except ScriptMissingError:
            continue
        definitions[definition.key] = definition
    return definitions
