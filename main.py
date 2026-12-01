from app.models.database import engine, Base
import app.models
from sqlalchemy.orm import Session
from scripts import (load_house_ids, upsert_source_listings,import_house_data, upload_all_house_images)
from app.s3_storage import upload_image


# if __name__ == "__main__":
#     rows = load_house_ids(
#         "all_house_id_4.jsonl",
#         kind=4
#     )

# upsert_source_listings(rows)


#import_house_data("all_house_data_merged.json")

#upload_image(r"memecat.jpg","rental-images","test/memecat.webp")

upload_all_house_images(r"C:\Users\49\Desktop\aipe_latetern\591web_crawler\house_images")