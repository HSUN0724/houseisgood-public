import boto3
from mypy_boto3_s3 import S3Client
from dotenv import load_dotenv
import os
from urllib.parse import quote_plus

load_dotenv()
db_url = os.getenv("S3_ENDPOINT")
KEY_ID = os.getenv("S3_ACCESS_KEY_ID")
S3_SECRET_ACCESS_KEY = os.getenv("S3_SECRET_ACCESS_KEY")

encoded_password = quote_plus(S3_SECRET_ACCESS_KEY)



def get_s3_client() -> S3Client:
    return boto3.client(
        "s3",
        endpoint_url=f"{db_url}",
        aws_access_key_id=f"{KEY_ID}",
        aws_secret_access_key=f"{encoded_password}",
    )