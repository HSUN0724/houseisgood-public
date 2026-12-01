"""SQL 樣式工具的共用實作（僅字串處理，不依賴任何 repository）。"""


def like_pattern(text: str) -> str:
    """把使用者輸入包成 ILIKE 樣式，並跳脫萬用字元（`%`、`_`、`\\\\`）。"""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
