import boto3
from botocore.config import Config
from django.conf import settings


def s3_client(public=False):
    """Client S3. public=True : signé pour l'adresse que le navigateur utilise (liens vidéo)."""
    return boto3.client(
        's3',
        endpoint_url=settings.S3_PUBLIC_URL if public else settings.S3_ENDPOINT_URL,
        aws_access_key_id=settings.S3_ACCESS_KEY_ID,
        aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
        region_name=settings.S3_REGION,
        config=Config(signature_version='s3v4', s3={'addressing_style': 'path'}),
    )
