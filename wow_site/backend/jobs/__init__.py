"""批次任務：任務目錄、執行器與 worker。

後台的「批次任務」頁只讀寫資料庫；真正執行的是一支獨立的 worker 行程
（`scripts/admin_job_worker.py`），見 `docs/design/admin.md` §9。
"""
