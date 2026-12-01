from .s3_client import get_s3_client
from dotenv import load_dotenv
import os
from botocore.exceptions import ClientError
from urllib.parse import quote
load_dotenv()
db_url = os.getenv("S3_ENDPOINT")
BUCKET_NAME = "rental-images"
S3_PUBLIC_URL = os.getenv(
    "S3_PUBLIC_URL",
    "http://localhost:8333",
).rstrip("/")

s3 = get_s3_client()


def upload_image(file_path: str, bucket: str, object_key: str,):
    try:
        s3.upload_file(
            file_path,
            bucket,
            object_key,
        )
        print(f"{object_key} 上傳成功")
    except ClientError as e:
        print(f"失敗: {e}")
    except Exception as e:
        print(f"失敗: {e}")


def list_image(Bucket: str):
    response = s3.list_objects_v2(Bucket=bucket)
    if 'Contents' in response:
        for obj in response['Contents']:
            print(obj['Key'])
    else:
        print("Bucket is empty.")


def build_image_url(bucket_name, object_name):
    url = f"{db_url}/{bucket_name}/{object_name}"
    return url


def count_images_in_bucket(bucket_name):
    # Initialize the S3 client
    s3_client = get_s3_client()

    # Use a paginator to handle buckets with > 1,000 items
    paginator = s3_client.get_paginator('list_objects_v2')

    # Common image extensions to look for
    image_extensions = ('.jpg', '.jpeg', '.png', '.gif',
                        '.webp', '.bmp', '.tiff')

    image_count = 0

    # Iterate through pages of objects
    for page in paginator.paginate(Bucket=bucket_name):
        # 'Contents' won't exist if the bucket is empty
        if 'Contents' in page:
            for obj in page['Contents']:
                # Check if the file key ends with an image extension
                if obj['Key'].lower().endswith(image_extensions):
                    image_count += 1

    return image_count


def build_image_url(object_key: str) -> str:
    encoded_key = quote(object_key, safe="/")

    return (
        f"{S3_PUBLIC_URL}/"
        f"{BUCKET_NAME}/"
        f"{encoded_key}"
    )


def get_listing_image_urls(
    source: str,
    source_listing_id: int,
) -> list[str]:
    prefix = f"{source}/{source_listing_id}/"

    response = s3.list_objects_v2(
        Bucket=BUCKET_NAME,
        Prefix=prefix,
    )

    object_keys = sorted(
        item["Key"]
        for item in response.get("Contents", [])
        if not item["Key"].endswith("/")
    )

    return [
        build_image_url(object_key)
        for object_key in object_keys
    ]


if __name__ == '__main__':
    print(count_images_in_bucket('rental-images'))

# print(build_image_url("rental-images","test/8013.png"))
