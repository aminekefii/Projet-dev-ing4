from datetime import timedelta
from pathlib import Path

from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.utils import timezone

from news.models import NewsImage

SEED_DIR = Path(__file__).resolve().parents[2] / 'seed_images'
IMAGE_SUFFIXES = {'.jpg', '.jpeg', '.png', '.webp', '.gif'}


class Command(BaseCommand):
    help = 'Uploads the demo news photos into the public S3 bucket.'

    def handle(self, *args, **options):
        created = 0
        now = timezone.now()
        # Only image files: skips Thumbs.db, desktop.ini and other files the OS drops into folders.
        images = sorted(p for p in SEED_DIR.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES)
        for i, path in enumerate(images):
            existing = NewsImage.objects.filter(image=f'news/{path.name}').first()
            if existing:
                # Ancienne installation : la ligne existe mais le fichier manque dans le bucket -> on le renvoie.
                if not default_storage.exists(existing.image.name):
                    with path.open('rb') as f:
                        default_storage.save(existing.image.name, File(f))
                continue
            news = NewsImage(size_bytes=path.stat().st_size)
            if default_storage.exists(f'news/{path.name}'):
                news.image.name = f'news/{path.name}'  # file kept from an earlier run (e.g. database reset)
            else:
                with path.open('rb') as f:
                    news.image.save(path.name, File(f), save=False)
            news.save()
            # Same spacing as frontend/src/api/fixtures.ts: first file newest, 3 days apart.
            NewsImage.objects.filter(pk=news.pk).update(uploaded_at=now - timedelta(days=i * 3 + 1))
            created += 1
        self.stdout.write(f'{created} demo news image(s) added.')
