"""房東照片辨識的獨立程序入口。

核心流程在 `backend.services.landlord_detection_service`；這裡只負責
stdin 的參數驗證與呼叫，讓 service 不必同時扮演 CLI。
"""

import json
import sys

from backend.services.landlord_detection_service import run_job


def main():
    payload = json.load(sys.stdin)
    house_id, keys = payload["house_id"], payload["expected_keys"]
    if (type(house_id) is not int or house_id <= 0 or not isinstance(keys, list)
            or not keys or any(not isinstance(key, str) or not key for key in keys)
            or len(keys) != len(set(keys))):
        raise ValueError("房東辨識工作參數無效")
    run_job(house_id, tuple(keys))


if __name__ == "__main__":
    main()
