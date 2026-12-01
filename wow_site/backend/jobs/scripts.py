"""可以從後台執行的「腳本與動作」白名單。

**這是唯一能決定「跑什麼程式」的地方，只能靠部署更新。** 資料庫裡的任務
（`wow.admin_job_definition`）只是從這裡挑一個「腳本＋動作」組合，再取個
名字；`argv`、`runner`、逾時上限都由這裡決定，後台改不到。

要新增一個**全新的腳本**：寫進 :data:`SCRIPTS` → PR → 部署。
要新增同一支腳本的另一個**動作**：也是在這裡加，因為那代表一段新的指令。
資料庫能做的只有「要不要把某個組合開成任務」，這樣就不會出現任意指令。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Action:
    """腳本的一個動作，例如 `sync_591 scan`。"""

    label: str
    #: 接在 `-m <module>` 之後的參數。
    argv: tuple[str, ...]


@dataclass(frozen=True)
class ScriptSpec:
    """一支可執行的腳本。"""

    label: str
    module: str
    #: 該由哪種 worker 執行（`server`／`windows`）；後台不可改。
    runner: str
    #: 逾時上限（秒）；資料庫的值可以更小，但不能超過這裡。
    timeout_seconds: int
    estimated_seconds: int
    default_every_minutes: int
    #: 會覆蓋資料的腳本，畫面上要顯示警告。
    danger: bool
    actions: dict[str, Action]


SCRIPTS: dict[str, ScriptSpec] = {
    "scripts.demo_job": ScriptSpec(
        label="示範任務",
        module="scripts.demo_job",
        runner="server",
        timeout_seconds=180,
        estimated_seconds=10,
        default_every_minutes=60,
        danger=False,
        actions={
            "sleep": Action(label="成功（10 秒）", argv=("--mode", "sleep")),
            "fail": Action(label="失敗（exit 3）", argv=("--mode", "fail")),
            "long": Action(label="長跑（60 秒）", argv=("--mode", "long")),
        },
    ),
}

# 之後要接的任務（等 Windows worker 就緒、確認相依後再加）：
#
#   scripts.sync_591        — scan / import-new / verify / images（runner="windows"）
#   scripts.classify_renovation — 需要 GPU 與分類器（runner="windows"）
#   scripts.classify_bathroom   — 同上
#
# `scripts.sync_source_data` 已經用自己的表頭掛進批次目錄，不在這份白名單。


def get_script(module: str) -> ScriptSpec | None:
    return SCRIPTS.get(module)


def resolve(script: str, action: str) -> tuple[ScriptSpec, Action] | None:
    """把「腳本＋動作」解析成可執行的設定；不認得就回 `None`。"""

    spec = SCRIPTS.get(script)
    if spec is None:
        return None
    chosen = spec.actions.get(action)
    if chosen is None:
        return None
    return spec, chosen


def build_argv(module: str, action: Action) -> tuple[str, ...]:
    """`python -m <module> <動作參數>`；不接受任何使用者輸入。"""

    return ("-m", module, *action.argv)
