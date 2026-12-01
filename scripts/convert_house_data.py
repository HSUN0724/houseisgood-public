from pathlib import Path

from scripts.import_crawler_listings import import_crawler_export


def import_house_data(file_path: str) -> int:
    return import_crawler_export(Path(file_path))