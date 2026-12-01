import json
from datetime import datetime
from zoneinfo import ZoneInfo
from app.models import SourceListing
#from upsert_source_listing import upsert_source_listings

def load_house_ids(file_path: str, kind: int):
    rows = []

    now = datetime.now(ZoneInfo("Asia/Taipei")).replace(
    second=0,
    microsecond=0
)

    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            item = json.loads(line)

            history_date = item.get("history_date")

            if history_date:
                history_date = datetime.strptime(
                    history_date,
                    "%Y-%m-%d"
                ).date()

            row = {
                "source": "591",
                "source_listing_id": int(item["house_id"]),
                "kind": kind,
                "source_history_date": history_date,
                "first_seen_at": now,
                "last_seen_at": now,
                "is_active": True,
                "missing_count": 0,
                "delisted_at": None,
            }

            rows.append(row)

    return rows

if __name__ == '__main__':
    rows = load_house_ids(r"C:\Users\49\Desktop\aipe_latetern\houseisgood\scripts\all_house_id_1.jsonl", kind=1)
    print(type(rows))
    #upsert_source_listings(rows)