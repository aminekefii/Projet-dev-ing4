import json

from botocore.exceptions import ClientError
from django.conf import settings
from django.core.management.base import BaseCommand

from config.storage import s3_client


def public_read_policy(bucket):
    """Lecture publique des fichiers (GetObject) sans droit de lister le bucket."""
    return json.dumps({
        'Version': '2012-10-17',
        'Statement': [{
            'Effect': 'Allow', 'Principal': '*', 'Action': 's3:GetObject', 'Resource': f'arn:aws:s3:::{bucket}/*',
        }],
    })


class Command(BaseCommand):
    help = 'Crée les buckets S3 (médias publics, cours privés) s\'ils manquent. Peut être relancée.'

    def handle(self, *args, **options):
        client = s3_client()
        for bucket in (settings.S3_MEDIA_BUCKET, settings.S3_COURSES_BUCKET):
            try:
                client.head_bucket(Bucket=bucket)
                self.stdout.write(f'exists   {bucket}')
            except ClientError as e:
                # Seul "absent" crée le bucket ; un refus (403, mauvaises clés) doit se voir, pas être masqué.
                if e.response['Error'].get('Code') not in ('404', 'NoSuchBucket', 'NotFound'):
                    raise
                client.create_bucket(Bucket=bucket)
                self.stdout.write(self.style.SUCCESS(f'created  {bucket}'))

        # Images publiques sur un S3 hébergé. SeaweedFS donne déjà ce droit via l'identité "anonymous"
        # (s3.json) ; s'il refuse les politiques de bucket, ce n'est pas bloquant.
        media = settings.S3_MEDIA_BUCKET
        try:
            client.put_bucket_policy(Bucket=media, Policy=public_read_policy(media))
            self.stdout.write(f'policy   {media}: public read, no listing')
        except ClientError as e:
            self.stdout.write(f'policy   {media}: not set ({e.response["Error"].get("Code")}); '
                              'make sure anonymous users can read its files')
