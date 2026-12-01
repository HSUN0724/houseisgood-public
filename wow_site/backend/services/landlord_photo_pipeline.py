"""房東照片分析協調：家具辨識與居住環境分析的分工。

兩個工作互相隔離：裝潢等級可獨立先跑；浴室乾濕分離必須等本次
YOLO 家具辨識結束，才有候選照片與門檻可用。
"""

from concurrent.futures import ThreadPoolExecutor

import structlog

from backend.config.settings import settings
from backend.services.landlord_detection_service import analyze_landlord_images
from backend.services.landlord_environment_service import analyze_part, mark_equipment_started

logger = structlog.get_logger("landlord.pipeline")


def analyze_landlord_listing(house_id, keys):
    if not settings.landlord_environment_enabled:
        if settings.detection_enabled:
            analyze_landlord_images(house_id, keys)
        return
    # 兩個本機工作即可：裝潢獨立執行；浴室等待本次 YOLO 工作結束再取候選。
    # 不使用同一份 session，也不以任一失敗取消另一份已保存的結果。
    if settings.detection_enabled:
        mark_equipment_started(house_id, keys)
    with ThreadPoolExecutor(max_workers=2) as pool:
        renovation = pool.submit(analyze_part, house_id, keys, "renovation")
        try:
            if settings.detection_enabled:
                analyze_landlord_images(house_id, keys)
        except Exception:
            logger.exception("房東家具分析失敗，保留獨立環境分析 house_id=%s", house_id)
        analyze_part(house_id, keys, "bathroom")
        renovation.result()
