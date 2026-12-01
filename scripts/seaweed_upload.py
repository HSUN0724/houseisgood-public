from pathlib import Path
from app.s3_storage import upload_image

def upload_all_house_images(root_dir: str):
    root = Path(root_dir)

    for house_dir in root.iterdir():

        if not house_dir.is_dir():
            continue

        house_id = house_dir.name

        print(f"開始上傳house_id: {house_id}")

        for image_path in house_dir.iterdir():
            if image_path.suffix.lower() not in {
                ".jpg",
                ".jpeg",
                ".png",
                ".webp"}:

                continue

            object_name = f"591/{house_id}/{image_path.name}"
            print(f"上傳: {image_path}")

            upload_image(file_path=str(image_path),bucket='rental-images',object_key=object_name)