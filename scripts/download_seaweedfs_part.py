import argparse
from pathlib import Path

from botocore.client import BaseClient

from app.s3_storage.s3_client import get_s3_client


# ============================================================
# 設定
# ============================================================

BUCKET_NAME = "rental-images"

# SeaweedFS 裡面的結構：
#
# rental-images/
# └── 591/
#     ├── 123456/
#     │   ├── 123456_001.jpg
#     │   ├── 123456_002.jpg
#     │   └── ...
#     ├── 123457/
#     └── ...
#
PREFIX = "591/"

# 要分成幾份
TOTAL_PARTS = 7


# ============================================================
# 1. 取得 SeaweedFS 裡面的所有圖片
# ============================================================

def get_all_objects(s3: BaseClient) -> list[dict]:
    """
    取得 Bucket 中 591/ 底下的所有 objects。

    使用 paginator 是因為 S3 list_objects_v2
    單次不能保證把大量 objects 全部回傳。
    """

    objects = []

    paginator = s3.get_paginator("list_objects_v2")

    print("正在讀取 SeaweedFS objects...")

    for page in paginator.paginate(
        Bucket=BUCKET_NAME,
        Prefix=PREFIX
    ):

        page_objects = page.get("Contents", [])

        objects.extend(page_objects)

        print(
            f"\r目前找到 {len(objects)} 個 objects",
            end=""
        )

    print()

    return objects


# ============================================================
# 2. 按照 house_id 分組
# ============================================================

def group_by_house_id(
    objects: list[dict]
) -> dict[str, list[str]]:
    """
    將所有 object 按照 house_id 分組。

    原始：

    591/123456/123456_001.jpg
    591/123456/123456_002.jpg
    591/123457/123457_001.jpg

    轉換成：

    {
        "123456": [
            "591/123456/123456_001.jpg",
            "591/123456/123456_002.jpg"
        ],

        "123457": [
            "591/123457/123457_001.jpg"
        ]
    }
    """

    houses: dict[str, list[str]] = {}

    for obj in objects:

        key = obj["Key"]

        # 去掉 PREFIX
        #
        # 591/123456/123456_001.jpg
        #
        # ↓
        #
        # 123456/123456_001.jpg

        relative_key = key.removeprefix(PREFIX)

        parts = relative_key.split("/")

        # 正常至少應該：
        #
        # [
        #     "123456",
        #     "123456_001.jpg"
        # ]

        if len(parts) < 2:
            continue

        house_id = parts[0]

        # 防止空 house_id
        if not house_id:
            continue

        # 防止資料夾本身被當成圖片
        filename = parts[-1]

        if not filename:
            continue

        houses.setdefault(
            house_id,
            []
        ).append(key)

    return houses


# ============================================================
# 3. 按圖片數量平均分成 7 份
# ============================================================

def split_houses(
    houses: dict[str, list[str]],
    total_parts: int = 7
) -> list[list[str]]:
    """
    將所有 house_id 按照「圖片數量」盡可能平均分配。

    原則：

    1. 同一個 house_id 絕對不拆開
    2. 圖片最多的 house 優先分配
    3. 每次分配給目前圖片數量最少的 part

    例如：

    House A = 50 images
    House B = 40 images
    House C = 20 images

    不會把 House A 拆成：

    Part 1 = 25
    Part 2 = 25

    而是整個 House A 一定在同一個 Part。
    """

    # --------------------------------------------------------
    # 計算每一間房有多少圖片
    # --------------------------------------------------------

    house_image_counts = [
        (
            house_id,
            len(keys)
        )
        for house_id, keys in houses.items()
    ]

    # --------------------------------------------------------
    # 圖片最多的 house 排最前面
    #
    # [
    #     ("123456", 50),
    #     ("123457", 45),
    #     ("123458", 30),
    #     ...
    # ]
    # --------------------------------------------------------

    house_image_counts.sort(
        key=lambda item: item[1],
        reverse=True
    )

    # --------------------------------------------------------
    # 建立 7 個 Part
    # --------------------------------------------------------

    parts: list[list[str]] = [
        []
        for _ in range(total_parts)
    ]

    # 記錄每個 Part 現在有多少張圖片
    part_image_counts = [
        0
        for _ in range(total_parts)
    ]

    # --------------------------------------------------------
    # 開始分配
    # --------------------------------------------------------

    for house_id, image_count in house_image_counts:

        # 找目前圖片總數最少的 Part
        smallest_part_index = min(
            range(total_parts),
            key=lambda i: part_image_counts[i]
        )

        # 整個 house 放進去
        parts[smallest_part_index].append(
            house_id
        )

        # 更新該 Part 的圖片數
        part_image_counts[smallest_part_index] += (
            image_count
        )

    return parts


# ============================================================
# 4. 檢查分配結果
# ============================================================

def validate_parts(
    houses: dict[str, list[str]],
    parts: list[list[str]]
):
    """
    確認：

    1. 所有 house_id 都有被分配
    2. 沒有 house_id 被重複分配
    """

    all_assigned_house_ids = [
        house_id
        for part in parts
        for house_id in part
    ]

    # 檢查總數
    if len(all_assigned_house_ids) != len(houses):

        raise RuntimeError(
            "House ID 分配數量錯誤！"
        )

    # 檢查重複
    if len(set(all_assigned_house_ids)) != len(houses):

        raise RuntimeError(
            "有 house_id 被重複分配！"
        )

    print()
    print("✓ 所有 house_id 都已分配")
    print("✓ 沒有 house_id 重複")


# ============================================================
# 5. 顯示 7 份統計
# ============================================================

def print_part_statistics(
    houses: dict[str, list[str]],
    parts: list[list[str]]
):
    """
    顯示每個 Part：

    - house 數量
    - image 數量
    """

    print()
    print("=" * 60)
    print("分配結果")
    print("=" * 60)

    total_images = 0

    for index, house_ids in enumerate(
        parts,
        start=1
    ):

        image_count = sum(
            len(houses[house_id])
            for house_id in house_ids
        )

        total_images += image_count

        print(
            f"Part {index}: "
            f"{len(house_ids):,} houses / "
            f"{image_count:,} images"
        )

    print("-" * 60)

    print(
        f"總房源數：{len(houses):,}"
    )

    print(
        f"總圖片數：{total_images:,}"
    )

    print("=" * 60)


# ============================================================
# 6. 下載指定 Part
# ============================================================

def download_part(
    s3: BaseClient,
    houses: dict[str, list[str]],
    house_ids: list[str],
    output_dir: Path
):
    """
    下載指定 Part。

    例如：

    house_images/
    └── part_1/
        ├── 123456/
        │   ├── 123456_001.jpg
        │   ├── 123456_002.jpg
        │   └── ...
        ├── 123789/
        └── ...
    """

    # --------------------------------------------------------
    # 計算這個 Part 總圖片數
    # --------------------------------------------------------

    total_images = sum(
        len(houses[house_id])
        for house_id in house_ids
    )

    downloaded = 0
    skipped = 0
    failed = 0

    print()
    print("=" * 60)
    print("開始下載")
    print("=" * 60)

    print(
        f"房源數：{len(house_ids):,}"
    )

    print(
        f"圖片數：{total_images:,}"
    )

    print(
        f"下載位置：{output_dir.resolve()}"
    )

    print("=" * 60)
    print()

    # --------------------------------------------------------
    # 每個 house
    # --------------------------------------------------------

    for house_index, house_id in enumerate(
        house_ids,
        start=1
    ):

        keys = houses[house_id]

        # 建立：
        #
        # house_images/
        # └── part_1/
        #     └── 123456/

        house_dir = (
            output_dir
            / house_id
        )

        house_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        print(
            f"\n"
            f"[House {house_index:,}/{len(house_ids):,}] "
            f"{house_id} "
            f"({len(keys)} images)"
        )

        # ----------------------------------------------------
        # 每張圖片
        # ----------------------------------------------------

        for key in keys:

            filename = Path(key).name

            local_path = (
                house_dir
                / filename
            )

            # ------------------------------------------------
            # 已存在就跳過
            # ------------------------------------------------

            if local_path.exists():

                skipped += 1

                print(
                    f"  SKIP  {filename}"
                )

                continue

            # ------------------------------------------------
            # 下載
            # ------------------------------------------------

            try:

                s3.download_file(
                    BUCKET_NAME,
                    key,
                    str(local_path)
                )

                downloaded += 1

                processed = (
                    downloaded
                    + skipped
                    + failed
                )

                print(
                    f"  "
                    f"[{processed:,}/{total_images:,}] "
                    f"DOWNLOAD {filename}"
                )

            except Exception as e:

                failed += 1

                print(
                    f"  ERROR {key}"
                )

                print(
                    f"        {e}"
                )

    # --------------------------------------------------------
    # 最終統計
    # --------------------------------------------------------

    print()
    print("=" * 60)
    print("下載完成")
    print("=" * 60)

    print(
        f"成功下載：{downloaded:,}"
    )

    print(
        f"已存在跳過：{skipped:,}"
    )

    print(
        f"下載失敗：{failed:,}"
    )

    print(
        f"總圖片數：{total_images:,}"
    )

    print("=" * 60)


# ============================================================
# Main
# ============================================================

def main():

    # --------------------------------------------------------
    # Command Line Arguments
    # --------------------------------------------------------

    parser = argparse.ArgumentParser(
        description=(
            "將 SeaweedFS 房源圖片按照 house_id "
            "平均分成 7 份並下載指定 Part"
        )
    )

    parser.add_argument(
        "--part",
        type=int,
        required=True,
        choices=range(
            1,
            TOTAL_PARTS + 1
        ),
        help=(
            "下載第幾份，例如："
            "--part 1"
        )
    )

    parser.add_argument(
        "--output",
        type=str,
        default="house_images",
        help=(
            "下載資料夾，"
            "預設為 house_images"
        )
    )

    args = parser.parse_args()

    # --------------------------------------------------------
    # 建立 S3 Client
    # --------------------------------------------------------

    s3 = get_s3_client()

    # --------------------------------------------------------
    # Step 1
    # 取得 SeaweedFS Objects
    # --------------------------------------------------------

    objects = get_all_objects(s3)

    print(
        f"找到 {len(objects):,} 個 objects"
    )

    if not objects:

        print(
            "沒有找到任何圖片，請確認："
        )

        print(
            f"Bucket = {BUCKET_NAME}"
        )

        print(
            f"Prefix = {PREFIX}"
        )

        return

    # --------------------------------------------------------
    # Step 2
    # 按照 house_id 分組
    # --------------------------------------------------------

    houses = group_by_house_id(
        objects
    )

    print(
        f"找到 {len(houses):,} 個 house_id"
    )

    if not houses:

        print(
            "沒有找到任何 house_id"
        )

        return

    # --------------------------------------------------------
    # Step 3
    # 平均分成 7 份
    # --------------------------------------------------------

    parts = split_houses(
        houses=houses,
        total_parts=TOTAL_PARTS
    )

    # --------------------------------------------------------
    # Step 4
    # 驗證
    # --------------------------------------------------------

    validate_parts(
        houses=houses,
        parts=parts
    )

    # --------------------------------------------------------
    # Step 5
    # 顯示統計
    # --------------------------------------------------------

    print_part_statistics(
        houses=houses,
        parts=parts
    )

    # --------------------------------------------------------
    # Step 6
    # 找使用者指定的 Part
    #
    # --part 1
    #
    # parts[0]
    # --------------------------------------------------------

    selected_house_ids = (
        parts[args.part - 1]
    )

    # --------------------------------------------------------
    # Step 7
    # 建立下載路徑
    #
    # house_images/
    # └── part_1/
    # --------------------------------------------------------

    output_dir = (
        Path(args.output)
        / f"part_{args.part}"
    )

    # --------------------------------------------------------
    # Step 8
    # 下載
    # --------------------------------------------------------

    download_part(
        s3=s3,
        houses=houses,
        house_ids=selected_house_ids,
        output_dir=output_dir
    )


if __name__ == "__main__":
    main()