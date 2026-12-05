from botocore.exceptions import ClientError
from django.conf import settings
from django.core.management.base import BaseCommand

from config.storage import s3_client


class Command(BaseCommand):
    help = 'Crée les buckets S3 (médias publics, cours privés) s\'ils manquent. Peut être relancée.'

    def handle(self, *args, **options):
        client = s3_client()
        for bucket in (settings.S3_MEDIA_BUCKET, settings.S3_COURSES_BUCKET):
            try:
                client.head_bucket(Bucket=bucket)
                self.stdout.write(f'exists   {bucket}')
            except ClientError:
                client.create_bucket(Bucket=bucket)
                self.stdout.write(self.style.SUCCESS(f'created  {bucket}'))
