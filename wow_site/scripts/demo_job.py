"""示範用的批次任務，讓後台的「批次任務」頁有東西可以跑。

刻意做成一支獨立腳本（而不是把程式碼塞在任務目錄裡），這樣示範的
就是真實任務的樣子：可以中斷重跑、把進度印到 stdout（後台會收進
`log_tail`）、用 exit code 表示成功或失敗。

---
label: 示範任務
runner: server
timeout_seconds: 180
estimated_seconds: 10
default_every_minutes: 60
danger: false
params:
  - name: mode
    label: 模式
    type: choice
    choices: [sleep, fail, long]
    default: sleep
    help: sleep：十秒後成功；fail：兩秒後失敗；long：六十秒
---

用法：

    uv run python -m scripts.demo_job --mode sleep   # 10 行，約 10 秒，exit 0
    uv run python -m scripts.demo_job --mode fail    # 2 秒後 exit 3
    uv run python -m scripts.demo_job --mode long    # 60 秒，每 5 秒一行
"""

from __future__ import annotations

import sys
import time

from scripts.batch_params import load_params


def sleep_mode() -> int:
    """每秒印一行，共十行。"""

    for step in range(1, 11):
        print(f"[demo.sleep] 第 {step}/10 步", flush=True)
        time.sleep(1)
    print("[demo.sleep] 完成", flush=True)
    return 0


def fail_mode() -> int:
    """印兩行後以 exit code 3 結束，模擬失敗的批次。"""

    print("[demo.fail] 開始處理…", flush=True)
    time.sleep(1)
    print("[demo.fail] 檢查資料來源…", flush=True)
    time.sleep(1)
    print("[demo.fail] 錯誤：資料來源連線逾時（模擬）", file=sys.stderr, flush=True)
    return 3


def long_mode() -> int:
    """跑 60 秒，用來驗證取消與逾時。"""

    for second in range(5, 65, 5):
        print(f"[demo.long] 已執行 {second}/60 秒", flush=True)
        time.sleep(5)
    print("[demo.long] 完成", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    config = load_params(path=__file__, argv=argv)

    if config["mode"] == "fail":
        return fail_mode()
    if config["mode"] == "long":
        return long_mode()
    return sleep_mode()


if __name__ == "__main__":
    raise SystemExit(main())
