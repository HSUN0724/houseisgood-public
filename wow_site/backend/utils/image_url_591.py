"""圖片網址處理。

目前房源圖片的原始網址來自 591 的 CDN，格式為：

    https://.../<id>.jpg!<size>.waterN.ext

其中 <size> 是「寬x高」（例如 1000x.water2.jpg），可能帶 ``fit.`` 前綴
（代表等比例縮放）。直接索取縮圖變體只要替換寬高即可，例如：

    1000x.water2.jpg  ->  210x158.water2.jpg
    fit.1000x.water2.jpg  ->  fit.210x158.water2.jpg

另有少數網址不是 591 圖片（例如 YouTube 影片縮圖），不含 ``!``，應原樣保留。

此模組是系統內唯一認知 591 網址格式的地方。圖片日後若改由自架物件儲存
（SeaweedFS）提供，本模組僅作為「尚未轉存的舊資料」的 fallback；呼叫方
不需要變動。
"""

import re

# 只替換 '!' 之後、緊接著副檔名之前的「寬x高」token，保留 fit. 前綴與 waterN.ext 後綴。
_SIZE_TOKEN = re.compile(r"(?<=!)((?:fit\.)?)\d+x(?=\.)")


def to_thumbnail(url: str, size: str = "210x158") -> str:
    """把（可能是原圖的）網址轉成指定尺寸的縮圖網址；無法識別格式時原樣回傳。"""
    if not url:
        return url
    if "!" not in url:
        return url
    return _SIZE_TOKEN.sub(lambda m: f"{m.group(1)}{size}", url)
