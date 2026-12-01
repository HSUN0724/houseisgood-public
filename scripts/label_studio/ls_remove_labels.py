#!/usr/bin/env python3
"""
ls_remove_labels.py — 從 Label Studio 的 annotation 中移除指定標籤的 region。

模式（三選一，互斥）:
  --remove-labels "a,b"   黑名單：移除這些標籤的框
  --keep-labels   "a,b"   白名單：只保留這些標籤，其餘框全移除
  --remove-orphans        移除「Labeling Interface (label_config) 沒定義」的標籤

資料來源（--source）:
  api（預設）  全部走 Label Studio API 列舉，永遠是最新狀態，不需本機快照
               （此站實測：113,602 個 task 約需 5 分鐘，會顯示進度與 ETA）
  db           用本機的 label_studio.sqlite3 快照列舉，秒級完成，但快照可能過期
               （無論哪一種，寫入前都會逐筆向線上複驗）

安全機制:
  * 預設 dry-run，需 --yes 才會寫入
  * 寫入前會互動確認（提醒先備份伺服器的 label_studio.sqlite3），--no-confirm 可略過
  * 寫入前自動備份原始 annotation JSON 到 ./label_studio_backup/
  * 每次寫入前先向線上 GET 驗證（避免蓋掉別人的變更）
  * 移除後變空的 annotation 依 --empty-policy 處理（delete = 還原成未標註）
  * 有任何一筆寫入失敗即停止

環境變數:
  LS_REFRESH   JWT refresh token（必填，或用 --refresh-token）
  LS_BASE_URL  Label Studio 網址（或用 --base-url）
  LS_DB_PATH   本機 sqlite 快照路徑（僅 --source db 需要）

範例:
  python -m scripts.label_studio.ls_remove_labels --project 2 --summary
  python -m scripts.label_studio.ls_remove_labels --project 2 --remove-orphans --dry-run
  python -m scripts.label_studio.ls_remove_labels --project 2 --remove-orphans --yes
  python -m scripts.label_studio.ls_remove_labels --project 2 --keep-labels "bed,chair" --dry-run

詳細說明與疑難排解請見同目錄 README.md。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

try:
    from loguru import logger
except ImportError:  # pragma: no cover
    sys.stderr.write(
        "需要 loguru。請用 uv 建立環境後再執行：\n"
        "  cd scripts/label_studio && uv sync\n"
        "或直接在該目錄用 uv 執行：\n"
        "  uv run ls_remove_labels.py --project 2 --summary\n"
    )
    raise SystemExit(2)

DEFAULT_BASE = "https://server.aipe04g01.example.com"
DEFAULT_DB = os.environ.get("LS_DB_PATH") or "label_studio.sqlite3"  # 僅 --source db 使用
DEFAULT_BACKUP = "label_studio_backup"  # 相對於「執行時所在目錄」

LABEL_RE = re.compile(r'<(?:Label|Choice)\b[^>]*?\bvalue="([^"]*)"', re.S)
LABEL_KEYS = (
    "rectanglelabels", "ellipselabels", "polygonlabels", "keypointlabels",
    "brushlabels", "labels", "choices", "taxonomy",
)
TS = time.strftime("%Y%m%d_%H%M%S")


def setup_logger(level: str = "INFO", log_file: str | None = None) -> None:
    """設定 loguru：一律輸出到 stderr，`log_file` 有給時再寫一份到檔案。

    stderr 的格式刻意不加時間／等級前綴，讓表格與清單維持對齊；
    嚴重程度靠 `<level>` 上色（TTY 時）與 `logger.warning/error/success` 區分。
    """
    logger.remove()
    logger.add(
        sys.stderr,
        level=level.upper(),
        format="<level>{message}</level>",
        colorize=sys.stderr.isatty(),
    )
    if log_file:
        logger.add(
            log_file,
            level=level.upper(),
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}",
            encoding="utf-8",
        )
        logger.info(f"log 檔：{log_file}")


# --------------------------------------------------------------------------- API
class Client:
    def __init__(self, base: str, refresh: str):
        self.base = base.rstrip("/")
        self.refresh = refresh
        self._tok = None
        self._lock = threading.Lock()

    def _access(self, force: bool = False) -> str:
        with self._lock:
            if self._tok is None or force:
                req = urllib.request.Request(
                    self.base + "/api/token/refresh",
                    data=json.dumps({"refresh": self.refresh}).encode(),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=30) as r:
                    self._tok = json.load(r)["access"]
            return self._tok

    def request(self, method: str, path: str, body=None):
        """-> (status_code, payload|text)"""
        last = (0, "no attempt")
        for attempt in range(3):
            tok = self._access(force=(attempt > 0))
            req = urllib.request.Request(
                self.base + path,
                data=json.dumps(body).encode() if body is not None else None,
                headers={"Authorization": "Bearer " + tok,
                         "Content-Type": "application/json"},
                method=method,
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    raw = r.read()
                    return r.status, (json.loads(raw) if raw else None)
            except urllib.error.HTTPError as e:
                raw = e.read().decode(errors="replace")
                last = (e.code, raw)
                if e.code == 401 and attempt < 2:
                    continue
                return last
            except Exception as e:  # network hiccup
                last = (0, str(e))
                time.sleep(0.5 * (attempt + 1))
        return last

    def get(self, path):
        return self.request("GET", path)

    def paginate(self, path: str, key="results", page_size=100, limit=None, extra="",
                 what: str = "任務", progress_every: int = 20):
        """逐頁抓取。

        實測：LS 伺服器會序列化查詢，這一端加併發反而讓單頁從 6s 變 42s（總時間不變），
        所以列舉維持序列，改用「進度 + ETA」讓使用者看得到進展。

        相容兩種回應形式：
          * LS tasks API：`{"tasks": [...], "total": N}` → 依 `total` 判斷結束
          * 一般 DRF：`{"results": [...], "next": ...}` → 抓到空頁為止
        """
        sep = "&" if "?" in path else "?"
        out, page, total, t0 = [], 1, None, time.time()
        while True:
            _, batch, total_now = self._page(path, sep, page, page_size, extra, key)
            if total_now is not None:
                total = total_now
            out.extend(batch)
            if not batch or (total is not None and page * page_size >= total):
                break
            if limit and len(out) >= limit:
                return out[:limit]
            if total and progress_every and page % progress_every == 0:
                npages = (total + page_size - 1) // page_size
                elapsed = time.time() - t0
                eta = elapsed / page * (npages - page)
                logger.info(
                    f"   {what}進度 {page}/{npages} 頁（已用 {elapsed/60:.1f} 分，預估剩 {eta/60:.1f} 分）")
            page += 1
        if total:
            logger.info(f"   {what}列舉完成：{len(out)} 筆（{time.time()-t0:.1f}s）")
        return out[:limit] if limit else out

    def _page(self, path, sep, page, page_size, extra, key):
        st, d = self.get(f"{path}{sep}page={page}&page_size={page_size}{extra}")
        if st != 200 or not isinstance(d, dict):
            raise RuntimeError(f"GET {path} page={page} -> HTTP {st}: {str(d)[:200]}")
        batch = d.get(key) or d.get("tasks") or d.get("results") or []
        return page, batch, d.get("total")


# --------------------------------------------------------------------- parsing
def config_labels(xml: str) -> list:
    return sorted({html.unescape(v) for v in LABEL_RE.findall(xml or "")})


def region_labels(reg: dict) -> list:
    v = reg.get("value") or {}
    out = []
    for k in LABEL_KEYS:
        val = v.get(k)
        if isinstance(val, list):
            out.extend(str(x) for x in val)
        elif isinstance(val, str):
            out.append(val)
    return out


def sig(result) -> list:
    return sorted((r.get("id"), tuple(sorted(region_labels(r)))) for r in (result or []))


def region_labels_multi(result) -> list:
    """把一份 result（region 列表）的所有標籤攤平。"""
    return [l for reg in (result or []) for l in region_labels(reg)]


# -------------------------------------------------------------------------- db
def db_conn(path: str):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def db_candidates(con, project=None, tasks=None, anns=None):
    sql, args = "SELECT id, task_id, project_id, result FROM task_completion", []
    where = []
    if anns:
        where.append("id IN (%s)" % ",".join("?" * len(anns)))
        args += list(anns)
    if tasks:
        where.append("task_id IN (%s)" % ",".join("?" * len(tasks)))
        args += list(tasks)
    if project is not None:
        where.append("project_id = ?")
        args.append(project)
    if where:
        sql += " WHERE " + " AND ".join(where)
    rows = con.execute(sql, args).fetchall()
    return [{"id": r[0], "task_id": r[1], "project": r[2], "result": json.loads(r[3]) if r[3] else []}
            for r in rows]


def _dm_filter(items) -> str:
    """把 Data Manager 的 filter 條件組成 `?query=` 用的 URL-encoded JSON。

    實測可用條件：
      * `filter:tasks:total_annotations` + `greater` + Number 0 → 只列有標註的 task
      * `filter:tasks:draft_exists` + `equal` + Boolean true → 只列有 draft 的 task
    """
    payload = {
        "filters": {"conjunction": "and", "items": items},
        "selectedItems": {"all": True, "excluded": []},
        "ordering": [],
    }
    return urllib.parse.quote(json.dumps(payload))


def api_candidates(client: Client, project: int, concurrency: int = 12, page_size: int = 1000):
    """純 API 列舉專案內所有 annotation。

    第一階段：用 DM filter `total_annotations > 0` 只列「有標註」的 task
              （實測 2,983 個 task 只要 3 頁、約 1 秒；全專案列舉要 114 頁、6 分鐘）。
    第二階段：對這些 task 併發 `GET /api/tasks/{id}/annotations/` 取標註內容。

    若 filter 不被支援（舊版 LS）會自動退回全專案列舉。
    """
    logger.info(f"   [1/2] 列舉有標註的 task（DM filter: total_annotations > 0）…")
    t0 = time.time()
    try:
        extra = "&query=" + _dm_filter([{"filter": "filter:tasks:total_annotations",
                                         "operator": "greater", "type": "Number", "value": 0}])
        tasks = client.paginate(f"/api/tasks/?project={project}", page_size=page_size,
                                extra=extra, what="task ")
    except Exception as exc:
        logger.warning(f"   過濾式列舉失敗（{exc}），退回全專案列舉（較慢）")
        tasks = client.paginate(f"/api/tasks/?project={project}", page_size=page_size, what="task ")
        tasks = [t for t in tasks if (t.get("total_annotations") or 0) > 0]
    logger.info(f"   有標註的 task：{len(tasks)} 個（{time.time()-t0:.1f}s）")

    out, failed, done = [], [], 0
    lock = threading.Lock()
    logger.info(f"   [2/2] 抓取 {len(tasks)} 個 task 的 annotation（併發 {concurrency}）…")
    t0 = time.time()

    def one(tid):
        st, d = client.get(f"/api/tasks/{tid}/annotations/")
        if st != 200:
            with lock:
                failed.append(tid)
            return []
        return [{"id": a["id"], "task_id": tid,
                 "project": a.get("project") or project,
                 "result": a.get("result") or []} for a in (d or [])]

    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        for res in ex.map(one, [t["id"] for t in tasks]):
            out.extend(res)
            done += 1
            if done % 500 == 0 or done == len(tasks):
                logger.info(f"   annotation 進度 {done}/{len(tasks)}（{time.time()-t0:.0f}s）")
    if failed:
        logger.warning(f"   ! 有 {len(failed)} 個 task 取不到 annotations：{failed[:5]}")
    return out


def api_drafts(client: Client, project: int, concurrency: int = 12, page_size: int = 1000):
    """列出專案內所有 draft（含 result）。

    1) 用 DM filter `draft_exists == true` 找出「有 draft 的 task」
       （實測 7 個 task，單頁即完成）
    2) 對每個 task 逐一 `GET /api/tasks/{id}/drafts` 取回完整內容

    ⚠️ 不要改用列表 `?fields=all` 的 `drafts` 欄位：實測它只會回**部分** draft
       （線上 7 筆 draft 只回 1 筆），會漏掉需要清理的 draft。
    """
    extra = "&query=" + _dm_filter([{"filter": "filter:tasks:draft_exists",
                                     "operator": "equal", "type": "Boolean", "value": True}])
    tasks = client.paginate(f"/api/tasks/?project={project}", page_size=page_size,
                            extra=extra, what="draft task ")
    tids = [t["id"] for t in tasks]
    logger.info(f"   有 draft 的 task：{len(tids)} 個，逐一取回 draft 內容…")

    out, failed = [], []
    lock = threading.Lock()

    def one(tid):
        st, d = client.get(f"/api/tasks/{tid}/drafts")     # 注意：LS 的路由沒有結尾斜線
        if st != 200:
            with lock:
                failed.append(tid)
            return []
        return [{"id": x["id"], "task_id": tid, "project": project,
                 "result": x.get("result") or []} for x in (d or [])]

    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        for res in ex.map(one, tids):
            out.extend(res)
    if failed:
        logger.warning(f"   ! 有 {len(failed)} 個 task 取不到 drafts：{failed[:5]}")
    return out


def db_drafts(con, project: int):
    rows = con.execute(
        "SELECT d.id, d.task_id, d.result FROM tasks_annotationdraft d "
        "JOIN task t ON t.id = d.task_id WHERE t.project_id = ?", (project,)).fetchall()
    return [{"id": r[0], "task_id": r[1], "project": project,
             "result": json.loads(r[2]) if r[2] else []} for r in rows]


def api_candidates_scoped(client: Client, project: int, tasks=None, anns=None, concurrency: int = 12):
    """只列舉指定的 `--task` / `--annotation`（不做全專案掃描）。"""
    out, lock = [], threading.Lock()

    if anns:
        def one_ann(aid):
            st, d = client.get(f"/api/annotations/{aid}")
            if st == 200 and isinstance(d, dict):
                return {"id": d["id"], "task_id": d.get("task"),
                        "project": d.get("project") or project,
                        "result": d.get("result") or []}
            with lock:
                logger.warning(f"   ! annotation {aid} -> HTTP {st}")
            return None

        with ThreadPoolExecutor(max_workers=concurrency) as ex:
            out = [c for c in ex.map(one_ann, anns) if c]
        if tasks:
            out = [c for c in out if c["task_id"] in set(tasks)]
        return out

    def one_task(tid):
        st, d = client.get(f"/api/tasks/{tid}/annotations/")
        if st != 200:
            with lock:
                logger.warning(f"   ! task {tid} annotations -> HTTP {st}")
            return []
        return [{"id": a["id"], "task_id": tid, "project": a.get("project") or project,
                 "result": a.get("result") or []} for a in (d or [])]

    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        for res in ex.map(one_task, tasks):
            out.extend(res)
    return out


# ---------------------------------------------------------------- 寫入前確認
BACKUP_REMINDER = """\
⚠️  即將透過 API 修改「線上」Label Studio 資料。
    • 本工具會自動把受影響的 annotation 原始 JSON 備份到 {backup_dir}/
    • 但「整個資料庫」請自行先備份，例如（在伺服器上執行）：
        ssh <user>@<server> 'cp "$DB" "$DB.bak-$(date +%Y%m%d_%H%M%S)"'
        # $DB 通常是 ~/.label-studio/label_studio.sqlite3
        # 找不到時：find / -name "label_studio.sqlite3" 2>/dev/null
    • 請勿使用 POST /api/projects/<id>/summary/reset/：
      LS 1.23.2 在 SQLite 上會把標籤計數器清成只剩 1 個標籤（詳見 README.md）。"""


def confirm_write(args, n_ops: int) -> bool:
    """寫入前的互動確認，回傳 True 表示可以繼續。

    * `--no-confirm`：直接通過（給排程／腳本用）
    * stdin 不是終端機：中止，避免無人值守時誤寫
    * 其他：顯示備份提醒，要求輸入 y
    """
    if args.no_confirm:
        logger.warning("（--no-confirm：略過寫入前確認）")
        return True

    logger.info("")
    logger.warning(BACKUP_REMINDER.format(backup_dir=args.backup_dir, server=args.base_url))
    logger.info(f"    本次將變更 {n_ops} 筆 annotation。")

    if not sys.stdin.isatty():
        logger.info("")
        logger.error("✗ 標準輸入不是終端機，無法互動確認，已中止（未做任何修改）。")
        logger.error("  若已確認備份、要在排程中執行，請加上 --no-confirm。")
        return False
    try:
        answer = input("    已備份伺服器資料庫了嗎？確定要寫入請輸入 y：").strip().lower()
    except (EOFError, KeyboardInterrupt):
        logger.info("")
        logger.warning("✗ 已取消，未做任何修改。")
        return False
    if answer in ("y", "yes"):
        return True
    logger.warning("✗ 已取消，未做任何修改。")
    return False


# ---------------------------------------------------------------- decisioning
def decide(regions, args, cfg_set):
    """回傳 (action, removed_regions, retained_regions, note)

    action: noop | patch | delete | skip
    """
    removed, retained, unparsed = [], [], 0
    for r in regions:
        origin = r.get("origin") or "manual"
        labs = region_labels(r)
        if not labs:
            unparsed += 1
            retained.append(r)
            continue
        if origin not in args.origins:
            retained.append(r)
            continue

        if args.remove_orphans:
            targets = [l for l in labs if l not in cfg_set]
            hit = bool(targets) if args.mixed == "any" else (len(targets) == len(labs))
        elif args.keep_labels:
            # 只要 region 有任何一個「要保留」的標籤就留下
            hit = not any(l in args.keep_set for l in labs)
        else:  # remove-labels (黑名單)
            targets = [l for l in labs if l in args.remove_set]
            hit = bool(targets) if args.mixed == "any" else (len(targets) == len(labs))

        (removed if hit else retained).append(r)

    note = f"unparsed_regions={unparsed}" if unparsed else ""

    if not regions:                       # 本來就是空的
        if args.cleanup_existing_empty and args.empty_policy == "delete":
            return "delete", [], [], "already-empty"
        return "noop", [], regions, "already-empty"
    if not removed:
        return "noop", [], regions, note
    if not retained:                      # 移除後會變空
        if args.empty_policy == "delete":
            return "delete", removed, [], note
        if args.empty_policy == "skip":
            return "skip", removed, [], note
        return "patch", removed, [], note  # keep（保留空標註）
    return "patch", removed, retained, note


def label_stats(candidates, cfg_set):
    per = defaultdict(Counter)
    region_counts = []
    for c in candidates:
        res = c["result"] or []
        region_counts.append(len(res))
        seen = set()
        for r in res:
            o = r.get("origin") or "manual"
            for l in region_labels(r):
                per[l]["regions"] += 1
                seen.add(l)
                per[l]["manual" if o == "manual" else ("pred-changed" if o == "prediction-changed" else "pred")] += 1
        for l in seen:
            per[l]["anns"] += 1
    return per, region_counts


# ------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="移除 Label Studio annotation 中指定標籤的 region",
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__)
    scope = ap.add_argument_group("範圍")
    scope.add_argument("--project", type=int, help="專案 id")
    scope.add_argument("--task", help="task id，逗號分隔")
    scope.add_argument("--annotation", help="annotation id，逗號分隔")

    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--remove-labels", help="黑名單：要移除的標籤，逗號分隔")
    mode.add_argument("--keep-labels", help="白名單：要保留的標籤，逗號分隔")
    mode.add_argument("--remove-orphans", action="store_true", help="移除 Labeling Interface 沒定義的標籤")

    ap.add_argument("--summary", action="store_true", help="只輸出標籤統計表")
    ap.add_argument("--empty-policy", choices=["delete", "keep", "skip"], default="delete",
                    help="移除後變空時：delete=刪除標註還原成未標註（預設）, keep=保留空標註, skip=跳過")
    ap.add_argument("--cleanup-existing-empty", action="store_true",
                    help="連「本來就是空的」annotation 也一併還原成未標註")
    ap.add_argument("--include-drafts", action="store_true",
                    help="一併清理 drafts（含目標標籤的 draft 會 PATCH 保留其他框，變空則刪除）")
    ap.add_argument("--trim-label-config", action="store_true",
                    help="把被移除的標籤從 Labeling Interface (label_config) 一起移除（需先清完標註/drafts）")
    ap.add_argument("--origins", default="manual,prediction,prediction-changed",
                    help="只處理這些 origin 的 region（預設全部）")
    ap.add_argument("--mixed", choices=["any", "all"], default="any",
                    help="一個 region 有多個標籤時：any=有任一目標標籤就移除（預設）, all=全部標籤都是目標才移除")
    ap.add_argument("--source", choices=["db", "api"], default="api",
                    help="api=全部走 API 列舉（預設，永遠最新）, db=用本機 sqlite 快照列舉（請求數較少）")
    ap.add_argument("--db-path", default=DEFAULT_DB, help="本機 sqlite 快照路徑（僅 --source db 使用）")
    ap.add_argument("--live-check", dest="live_check", action="store_true", default=True,
                    help="寫入/乾跑前向線上 GET 驗證（預設開）")
    ap.add_argument("--no-live-check", dest="live_check", action="store_false")
    ap.add_argument("--dry-run", dest="yes", action="store_false", default=False,
                    help="只顯示影響清單（預設行為）")
    ap.add_argument("--yes", dest="yes", action="store_true", help="真的寫入")
    ap.add_argument("--no-confirm", dest="no_confirm", action="store_true",
                    help="寫入前不互動確認（排程／腳本用；請自行確保已備份 DB）")
    ap.add_argument("--base-url", default=os.environ.get("LS_BASE_URL", DEFAULT_BASE))
    ap.add_argument("--refresh-token", default=os.environ.get("LS_REFRESH"))
    ap.add_argument("--concurrency", type=int, default=12)
    ap.add_argument("--page-size", type=int, default=1000,
                    help="API 列舉每頁筆數（預設 1000；實測此站約 3 秒/頁）")
    ap.add_argument("--backup-dir", default=DEFAULT_BACKUP)
    ap.add_argument("--report", dest="report", action="store_true", default=True)
    ap.add_argument("--no-report", dest="report", action="store_false")
    ap.add_argument("--log-level", default=os.environ.get("LS_LOG_LEVEL", "INFO"),
                    help="loguru 等級：DEBUG/INFO/WARNING/ERROR（預設 INFO，可用 LS_LOG_LEVEL）")
    ap.add_argument("--log-file", default=os.environ.get("LS_LOG_FILE"),
                    help="額外把 log 寫入這個檔案（含時間與等級）")
    args = ap.parse_args()
    setup_logger(args.log_level, args.log_file)

    if not (args.project or args.task or args.annotation):
        ap.error("至少要給 --project / --task / --annotation 之一")
    if not args.summary and not (args.remove_labels or args.keep_labels or args.remove_orphans) \
            and not args.cleanup_existing_empty and not args.trim_label_config:
        ap.error("請指定 --summary 或 --remove-labels/--keep-labels/--remove-orphans"
                 "（或 --cleanup-existing-empty / --trim-label-config）")

    args.remove_set = {s.strip() for s in (args.remove_labels or "").split(",") if s.strip()}
    args.keep_set = {s.strip() for s in (args.keep_labels or "").split(",") if s.strip()}
    args.origins = {s.strip() for s in args.origins.split(",") if s.strip()}
    tasks = [int(x) for x in args.task.split(",")] if args.task else None
    anns = [int(x) for x in args.annotation.split(",")] if args.annotation else None
    # 備份目錄：相對路徑以「目前工作目錄」為基準
    args.backup_dir = os.path.abspath(args.backup_dir)
    os.makedirs(args.backup_dir, exist_ok=True)

    if not args.refresh_token:
        ap.error("需要 refresh token：--refresh-token 或環境變數 LS_REFRESH")

    client = Client(args.base_url, args.refresh_token)

    # --- 取得專案 / label_config ---
    project = args.project
    if project is None:
        # 沒給 --project 時，從 task / annotation 反查（走 API，不需要本機快照）
        if args.task:
            st0, d0 = client.get(f"/api/tasks/{tasks[0]}/")
            project = (d0 or {}).get("project") if isinstance(d0, dict) else None
        else:
            st0, d0 = client.get(f"/api/annotations/{anns[0]}/")
            project = (d0 or {}).get("project") if isinstance(d0, dict) else None
        if not project:
            logger.error("無法從 --task/--annotation 反查 project，請直接指定 --project")
            return 2

    st, proj = client.get(f"/api/projects/{project}/")
    if st != 200:
        logger.error(f"無法取得 project {project}: HTTP {st} {str(proj)[:200]}")
        return 2
    cfg_set = set(config_labels(proj.get("label_config", "")))
    logger.info(f"專案 {project} ({proj.get('title')}) — Labeling Interface 定義 {len(cfg_set)} 個標籤")

    # --- 取得候選 annotation ---
    t0 = time.time()
    if args.source == "db":
        if not os.path.exists(args.db_path):
            logger.warning(f"找不到快照 {args.db_path}，改用 --source api")
            args.source = "api"
    if args.source == "db":
        logger.info(f"列舉來源：本機快照 {args.db_path}")
        con = db_conn(args.db_path)
        cands = db_candidates(con, project, tasks, anns)
        con.close()
    else:
        logger.info("列舉來源：API")
        if anns or tasks:
            cands = api_candidates_scoped(client, project, tasks, anns, args.concurrency)
        else:
            cands = api_candidates(client, project, args.concurrency, args.page_size)
        if anns:
            cands = [c for c in cands if c["id"] in set(anns)]
        if tasks:
            cands = [c for c in cands if c["task_id"] in set(tasks)]
    logger.info(f"候選 annotation：{len(cands)} 筆（{time.time()-t0:.1f}s）")

    # --- 取得 drafts（--include-drafts）---
    drafts = []
    if args.include_drafts:
        try:
            if args.source == "db":
                con = db_conn(args.db_path)
                drafts = db_drafts(con, project)
                con.close()
            else:
                drafts = api_drafts(client, project, args.concurrency, args.page_size)
            logger.info(f"候選 draft：{len(drafts)} 筆")
        except Exception as exc:
            logger.warning(f"取得 drafts 失敗，略過 drafts：{exc}")

    # --- summary ---
    per, region_counts = label_stats(cands, cfg_set)
    if args.summary:
        logger.info("")
        logger.info(f"{'label':<22}{'in_cfg':>7}{'regions':>9}{'anns':>7}{'manual':>8}{'pred':>7}{'pred-chg':>10}")
        logger.info("-" * 72)
        for l, s in sorted(per.items(), key=lambda kv: -kv[1]["regions"]):
            logger.info(f"{l:<22}{('✔' if l in cfg_set else '✘'):>7}{s['regions']:>9}{s['anns']:>7}"
                f"{s['manual']:>8}{s['pred']:>7}{s['pred-changed']:>10}")
        orph = sorted(l for l in per if l not in cfg_set)
        logger.info("")
        logger.info(f"annotation={len(cands)}  region={sum(region_counts)}  "
            f"每筆框數 min={min(region_counts, default=0)} avg={sum(region_counts)/max(len(cands),1):.1f} "
            f"max={max(region_counts, default=0)}")
        empty = [c["id"] for c in cands if not c["result"]]
        (logger.warning if orph else logger.info)(f"孤兒標籤（Labeling Interface 沒定義）：{orph or '無'}")
        (logger.warning if empty else logger.info)(f"已經是空標註的 annotation：{len(empty)} 筆")
        if drafts:
            dl = Counter(l for d in drafts for l in region_labels_multi(d["result"]))
            logger.info(f"drafts：{len(drafts)} 筆，標籤統計 {dict(sorted(dl.items(), key=lambda kv: -kv[1]))}")
        if not args.yes and not (args.remove_labels or args.keep_labels or args.remove_orphans):
            return 0

    # --- 決策 ---
    plan = []
    for c in cands:
        action, removed, retained, note = decide(c["result"], args, cfg_set)
        if action == "noop":
            continue
        plan.append({
            "ann_id": c["id"], "task_id": c["task_id"], "project": c["project"],
            "action": action, "before": len(c["result"]), "after": len(retained),
            "removed_ids": [r.get("id") for r in removed],
            "removed_labels": sorted({l for r in removed for l in region_labels(r)}),
            "kept_ids": sorted(str(r.get("id")) for r in retained),
            "note": note, "status": "planned", "detail": "",
        })

    if not args.yes and args.live_check and plan:
        logger.info("")
        logger.info(f"向線上驗證 {len(plan)} 筆（並以線上現況重新計算）…")
        global_plan = plan

        def live_one(p):
            st, d = client.get(f"/api/annotations/{p['ann_id']}")
            return p, st, d

        with ThreadPoolExecutor(max_workers=args.concurrency) as ex:
            for p, st, d in ex.map(live_one, global_plan):
                if st == 404:
                    p.update(action="noop", note="線上已不存在", before=0, after=0)
                    continue
                if st != 200:
                    p.update(note=f"live HTTP {st}", status="error")
                    continue
                live_res = d.get("result") or []
                a2, rem2, ret2, note2 = decide(live_res, args, cfg_set)
                if a2 != p["action"]:
                    p["note"] = ((p["note"] + " | ") if p["note"] else "") + "線上與快照不同，以線上為準"
                p["action"] = a2
                p["before"] = len(live_res)
                p["after"] = len(ret2)
                p["removed_ids"] = [r.get("id") for r in rem2]
                p["removed_labels"] = sorted({l for r in rem2 for l in region_labels(r)})
                p["kept_ids"] = sorted(str(r.get("id")) for r in ret2)
                p["note"] = note2 or p["note"]
        plan[:] = [p for p in plan if p["action"] != "noop" and p["status"] != "error"]

    # --- draft 決策 ---
    draft_plan = []
    for d in drafts:
        action, removed, retained, note = decide(d["result"], args, cfg_set)
        if action == "noop":
            continue
        draft_plan.append({
            "draft_id": d["id"], "task_id": d["task_id"], "project": d["project"],
            "action": action, "before": len(d["result"]), "after": len(retained),
            "removed_ids": [r.get("id") for r in removed],
            "removed_labels": sorted({l for r in removed for l in region_labels(r)}),
            "kept_ids": sorted(str(r.get("id")) for r in retained),
            "note": note, "status": "planned", "detail": "",
        })

    n_patch = sum(1 for p in plan if p["action"] == "patch")
    n_del = sum(1 for p in plan if p["action"] == "delete")
    n_skip = sum(1 for p in plan if p["action"] == "skip")
    rem_regions = sum(len(p["removed_ids"]) for p in plan)
    logger.info("")
    logger.info(f"影響：annotation={len(plan)}  region={rem_regions}  "
        f"→ patch={n_patch}  delete(還原未標註)={n_del}  skip={n_skip}")
    if draft_plan:
        d_del = sum(1 for p in draft_plan if p["action"] == "delete")
        d_patch = sum(1 for p in draft_plan if p["action"] == "patch")
        logger.info(f"影響：draft={len(draft_plan)} 筆  → patch={d_patch}  delete={d_del}")
    del_tasks = sorted({p['task_id'] for p in plan if p['action'] == 'delete'})
    if del_tasks:
        logger.warning(f"會被還原成「未標註」的 task：{len(del_tasks)} 個  {del_tasks[:15]}{' …' if len(del_tasks)>15 else ''}")

    if not plan and not draft_plan:
        logger.success("沒有需要處理的項目。")
        return 0
    if not args.yes:
        logger.info("")
        logger.warning("（dry-run，未寫入。加 --yes 才會真的執行）")
        logger.info(f"{'ann_id':>7} {'task_id':>8} {'action':<7}{'before':>7}{'after':>6}  removed")
        for p in plan[:40]:
            logger.info(f"{p['ann_id']:>7} {p['task_id']:>8} {p['action']:<7}{p['before']:>7}{p['after']:>6}  "
                f"{','.join(p['removed_labels'])} ids={p['removed_ids']} {p['note']}")
        if len(plan) > 40:
            logger.info(f"... 其餘 {len(plan)-40} 筆見報表")
        if draft_plan:
            logger.info("")
            logger.info(f"{'draft_id':>8} {'task_id':>8} {'action':<7}{'before':>7}{'after':>6}  removed")
            for p in draft_plan:
                logger.info(f"{p['draft_id']:>8} {p['task_id']:>8} {p['action']:<7}{p['before']:>7}{p['after']:>6}  "
                    f"{','.join(p['removed_labels'])} ids={p['removed_ids']} {p['note']}")
        if args.report:
            write_report(args, plan, draft_plan)
        logger.info("")
        logger.info("提醒：改用 --yes 寫入前，請先備份伺服器上的 label_studio.sqlite3"
            "（見 README.md「上線前檢查」）；寫入時會再互動確認一次。")
        return 0

    # --- 寫入 ---
    if not confirm_write(args, len(plan) + len(draft_plan)):
        return 1
    logger.info("")
    logger.info("=== 開始寫入 ===")
    client._access()  # 先取一次 token
    backups, removed_dump = {}, {}

    def verify_live(p):
        st, d = client.get(f"/api/annotations/{p['ann_id']}")
        if st != 200:
            return None, f"GET HTTP {st}"
        local = next(c for c in cands if c["id"] == p["ann_id"])
        if sig(d.get("result")) != sig(local["result"]):
            return None, "線上內容與快照不一致，已跳過"
        return d, ""

    order = sorted(plan, key=lambda p: p["task_id"])
    for i, p in enumerate(order, 1):
        d, err = verify_live(p) if args.live_check else ({}, "")
        if err:
            p["status"], p["detail"] = "skipped", err
            logger.info(f"[{i}/{len(order)}] ann {p['ann_id']}: {err}")
            continue
        if d:
            backups[p["ann_id"]] = d
        if p["action"] == "delete":
            st, resp = client.request("DELETE", f"/api/annotations/{p['ann_id']}")
            ok = st in (204, 200)
        else:
            keep = [r for r in (d.get("result") if d else []) or [] if str(r.get("id")) in set(p["kept_ids"])]
            if not keep and (d or {}).get("result"):
                p["status"], p["detail"] = "skipped", "kept 比對失敗"
                logger.error(f"[{i}/{len(order)}] ann {p['ann_id']}: kept 比對失敗，跳過")
                continue
            body = {"result": keep, "project": p["project"], "task": p["task_id"]}
            st, resp = client.request("PATCH", f"/api/annotations/{p['ann_id']}", body)
            ok = st in (200, 201)
        p["status"] = "ok" if ok else "failed"
        p["detail"] = "" if ok else f"HTTP {st} {str(resp)[:160]}"
        removed_dump[str(p["ann_id"])] = {"task": p["task_id"], "action": p["action"],
                                          "removed_labels": p["removed_labels"],
                                          "regions": [r for r in (backups.get(p["ann_id"], {}).get("result") or [])
                                                      if str(r.get("id")) in set(p["removed_ids"])]}
        (logger.info if ok else logger.error)(
            f"[{i}/{len(order)}] ann {p['ann_id']} ({p['action']}): HTTP {st} "
            f"{p['before']}→{p['after']} {'OK' if ok else 'FAIL ' + p['detail']}")
        if not ok:
            logger.error("失敗即停。")
            break

    ts = time.strftime("%Y%m%d_%H%M%S")
    if backups:
        p1 = os.path.join(args.backup_dir, f"annotations_before_{ts}.json")
        json.dump(backups, open(p1, "w"), ensure_ascii=False, indent=2)
        logger.info(f"備份原始標註 -> {p1}")
    if removed_dump:
        p2 = os.path.join(args.backup_dir, f"removed_regions_{ts}.json")
        json.dump(removed_dump, open(p2, "w"), ensure_ascii=False, indent=2)
        logger.info(f"被移除的 region -> {p2}")

    # --- 寫入 drafts ---
    if draft_plan:
        dp = os.path.join(args.backup_dir, f"drafts_before_{ts}.json")
        json.dump({d["id"]: d for d in drafts}, open(dp, "w"), ensure_ascii=False, indent=2)
        logger.info(f"備份原始 drafts -> {dp}")
        logger.info("")
        logger.info(f"=== 處理 drafts（{len(draft_plan)} 筆）===")
        for i, p in enumerate(draft_plan, 1):
            if p["action"] == "delete":
                st, resp = client.request("DELETE", f"/api/drafts/{p['draft_id']}/")
                ok = st in (200, 204)
            else:
                st, d = client.get(f"/api/drafts/{p['draft_id']}/")
                if st != 200 or not isinstance(d, dict):
                    p["status"], p["detail"] = "skipped", f"GET HTTP {st}"
                    logger.warning(f"[{i}/{len(draft_plan)}] draft {p['draft_id']}: 取不到，跳過")
                    continue
                keep = [r for r in (d.get("result") or [])
                        if str(r.get("id")) in set(p["kept_ids"])]
                st, resp = client.request("PATCH", f"/api/drafts/{p['draft_id']}/", {"result": keep})
                ok = st in (200, 201)
            p["status"] = "ok" if ok else "failed"
            p["detail"] = "" if ok else f"HTTP {st} {str(resp)[:160]}"
            (logger.info if ok else logger.error)(
                f"[{i}/{len(draft_plan)}] draft {p['draft_id']} ({p['action']}): HTTP {st} "
                f"{p['before']}→{p['after']} {'OK' if ok else 'FAIL ' + p['detail']}")
            if not ok:
                logger.error("失敗即停。")
                break

    # --- 驗證 ---
    logger.info("")
    logger.info("=== 驗證 ===")
    ok = bad = 0
    for p in plan:
        if p["status"] != "ok":
            continue
        st, d = client.get(f"/api/annotations/{p['ann_id']}")
        if p["action"] == "delete":
            # annotation 應該不存在了，改驗 task 狀態
            st2, t = client.get(f"/api/tasks/{p['task_id']}")
            if st == 404 and st2 == 200:
                p["detail"] = f"task is_labeled={t.get('is_labeled')} total_annotations={t.get('total_annotations')}"
                good = t.get("is_labeled") is False or (t.get("total_annotations") or 0) > 0
            else:
                good = False
                p["detail"] = f"annotation 仍存在 (HTTP {st}) / task HTTP {st2}"
        else:
            res = (d or {}).get("result") or []
            good = st == 200 and sorted(str(r.get("id")) for r in res) == p["kept_ids"]
            p["detail"] = f"regions={len(res)}" + ("" if good else " 與預期不符")
        p["verified"] = good
        ok += good
        bad += (not good)
        (logger.info if good else logger.error)(f"  ann {p['ann_id']} ({p['action']}): {'OK' if good else 'FAIL'} {p['detail']}")
    for p in draft_plan:
        if p["status"] != "ok":
            continue
        st, d = client.get(f"/api/drafts/{p['draft_id']}/")
        if p["action"] == "delete":
            good = st == 404
            p["detail"] = f"HTTP {st}"
        else:
            res = (d or {}).get("result") or [] if isinstance(d, dict) else []
            good = st == 200 and sorted(str(r.get("id")) for r in res) == p["kept_ids"]
            p["detail"] = f"regions={len(res)}" + ("" if good else " 與預期不符")
        p["verified"] = good
        ok += good
        bad += (not good)
        (logger.info if good else logger.error)(
            f"  draft {p['draft_id']} ({p['action']}): {'OK' if good else 'FAIL'} {p['detail']}")
    (logger.success if bad == 0 else logger.error)(f"驗證：OK={ok} FAIL={bad}")

    # --- 縮減 Labeling Interface ---
    if args.trim_label_config:
        remove = labels_to_remove(args, cfg_set)
        logger.info("")
        if not remove:
            logger.warning("--trim-label-config：沒有要移除的標籤（未指定模式，或孤兒模式無可移除）")
        else:
            logger.info(f"=== 縮減 Labeling Interface：移除 {sorted(remove)} ===")
            new_cfg = trim_label_config(proj.get("label_config", ""), remove)
            kept_missing = (cfg_set - remove) - set(config_labels(new_cfg))
            if kept_missing:
                logger.error(f"trim 後缺少應保留的標籤 {sorted(kept_missing)}，未更新")
                bad += 1
            else:
                st, resp = client.request("PATCH", f"/api/projects/{project}/",
                                          {"label_config": new_cfg})
                if st in (200, 201):
                    logger.success(f"label_config 已更新：{len(cfg_set)} → {len(config_labels(new_cfg))} 個標籤")
                else:
                    logger.error(f"label_config 更新失敗 HTTP {st}：{str(resp)[:300]}")
                    bad += 1

    if args.report:
        write_report(args, plan, draft_plan)
    return 0 if bad == 0 else 1


def labels_to_remove(args, cfg_set) -> set:
    """由模式推導「要從 Labeling Interface 移除」的標籤集合。"""
    if args.remove_labels:
        return set(args.remove_set)
    if args.keep_labels:
        return {l for l in cfg_set if l not in args.keep_set}
    return set()      # --remove-orphans 移除的本來就不在 config 內


def trim_label_config(cfg: str, remove) -> str:
    """移除 label_config 內指定標籤的 <Label>/<Choice> 元素，其餘原樣保留。"""
    pattern = re.compile(r'[ \t]*<(Label|Choice)\b[^>]*?\bvalue="([^"]*)"[^>]*?/>')

    def repl(match):
        return "" if html.unescape(match.group(2)) in remove else match.group(0)

    new = pattern.sub(repl, cfg)
    return re.sub(r"\n[ \t]*\n[ \t]*\n+", "\n\n", new)


def write_report(args, plan, draft_plan=None):
    base = os.path.join(args.backup_dir, f"report_{TS}")
    with open(base + ".json", "w") as f:
        json.dump({"args": {k: v for k, v in vars(args).items()
                            if k not in ("refresh_token",)},
                   "annotations": plan, "drafts": draft_plan or []}, f,
                  ensure_ascii=False, indent=2, default=str)
    cols = ["ann_id", "draft_id", "task_id", "project", "action", "before", "after",
            "removed_labels", "removed_ids", "kept_ids", "status", "verified", "detail", "note"]
    with open(base + ".csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for p in list(plan) + list(draft_plan or []):
            row = dict(p)
            for k in ("removed_labels", "removed_ids", "kept_ids"):
                row[k] = ",".join(str(x) for x in row.get(k) or [])
            w.writerow(row)
    logger.info(f"報表 -> {base}.csv / .json")


if __name__ == "__main__":
    sys.exit(main())
