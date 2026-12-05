from io import StringIO
import shutil
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from accounts.models import ADMIN, STUDENT, User

from .models import NewsImage

PASSWORD = 'blue-falcon-42'
URL = '/api/news/'
MAX = 5 * 1024 * 1024

PNG = b'\x89PNG\r\n\x1a\n'
JPEG = b'\xff\xd8\xff\xe0'
GIF = b'GIF89a'
WEBP = b'RIFF\x00\x00\x00\x00WEBPVP8 '

def image(head=PNG, size=100, filename='photo.png'):
    return SimpleUploadedFile(filename, head + b'\x00' * (size - len(head)), content_type='image/png')


class NewsTests(APITestCase):
    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.get('/api/auth/csrf/')

    # --- helpers ---

    def make_user(self, email, role):
        user = User.objects.create_user(email=email, password=PASSWORD, first_name='T', last_name='U')
        user.groups.add(Group.objects.get(name=role))
        return user

    def sign_in(self, user):
        self.client.logout()
        self.client.force_login(user)
        self.client.get('/api/auth/csrf/')

    def sign_in_admin(self):
        self.sign_in(self.make_user('admin@tek-up.de', ADMIN))

    def post(self, url, data=None, fmt='multipart'):
        token = self.client.cookies['csrftoken'].value
        return self.client.post(url, data or {}, format=fmt, HTTP_X_CSRFTOKEN=token)

    def upload(self, file):
        return self.post(URL, {'image': file})

    # --- upload ---

    def test_admin_uploads_image(self):
        self.sign_in_admin()
        r = self.upload(image(size=1234))
        self.assertEqual((r.status_code, r.data['message']), (201, "Image uploaded — it's now live on the homepage."))
        n = NewsImage.objects.get()
        name = Path(n.image.name).name
        self.assertRegex(name, r'^news_\d+_[0-9a-f]{8}\.png$')
        self.assertEqual(n.image.name, f'news/{name}')
        self.assertTrue(default_storage.exists(n.image.name))
        self.assertEqual(n.size_bytes, 1234)

    def test_types_detected_from_content(self):
        self.sign_in_admin()
        for head, ext in ((JPEG, 'jpg'), (GIF, 'gif'), (WEBP, 'webp')):
            with self.subTest(ext=ext):
                self.assertEqual(self.upload(image(head, filename='x.png')).status_code, 201)
                self.assertTrue(NewsImage.objects.first().image.name.endswith(f'.{ext}'))
        before = NewsImage.objects.count()
        r = self.upload(SimpleUploadedFile('evil.png', b'hello, I am not an image', content_type='image/png'))
        self.assertEqual((r.status_code, r.data['detail']), (400, 'Unsupported format. Use JPG, PNG, WEBP or GIF.'))
        self.assertEqual(NewsImage.objects.count(), before)

    def test_size_limit(self):
        self.sign_in_admin()
        self.assertEqual(self.upload(image(size=MAX)).status_code, 201)
        r = self.upload(image(size=MAX + 1))
        self.assertEqual((r.status_code, r.data['detail']), (400, 'The file is too large (max 5 MB).'))
        self.assertEqual(NewsImage.objects.count(), 1)

    def test_no_file(self):
        self.sign_in_admin()
        r = self.post(URL, {})
        self.assertEqual((r.status_code, r.data['detail']), (400, 'Please choose an image to upload.'))
        r = self.post(URL, {'image': 'not a file'})
        self.assertEqual((r.status_code, r.data['detail']), (400, 'Please choose an image to upload.'))

    # --- list ---

    def test_public_list_newest_first(self):
        self.sign_in_admin()
        self.upload(image())
        self.upload(image(JPEG))
        old, new = NewsImage.objects.order_by('id')
        NewsImage.objects.filter(pk=old.pk).update(uploaded_at=timezone.now() - timedelta(days=1))
        self.client.logout()

        r = self.client.get(URL)
        self.assertEqual(r.status_code, 200)
        self.assertEqual([i['id'] for i in r.data], [new.id, old.id])
        self.assertEqual(set(r.data[0]), {'id', 'name', 'url', 'sizeBytes', 'uploadedAt'})
        self.assertEqual(r.data[0]['name'], Path(new.image.name).name)
        row = NewsImage.objects.get(pk=r.data[0]['id'])
        self.assertEqual(r.data[0]['url'], default_storage.url(row.image.name))

    # --- delete ---

    def test_delete_removes_file(self):
        self.sign_in_admin()
        self.upload(image())
        n = NewsImage.objects.get()
        r = self.post(f'{URL}{n.id}/delete/')
        self.assertEqual((r.status_code, r.data['message']), (200, 'Image removed.'))
        self.assertFalse(NewsImage.objects.exists())
        self.assertFalse(default_storage.exists(n.image.name))
        r = self.post(f'{URL}{n.id}/delete/')
        self.assertEqual((r.status_code, r.data['detail']), (404, 'File not found.'))

    def test_delete_with_missing_file(self):
        self.sign_in_admin()
        self.upload(image())
        n = NewsImage.objects.get()
        default_storage.delete(n.image.name)
        r = self.post(f'{URL}{n.id}/delete/')
        self.assertEqual(r.status_code, 200)
        self.assertFalse(NewsImage.objects.exists())

    def test_upload_and_delete_need_admin(self):
        self.sign_in_admin()
        self.upload(image())
        n = NewsImage.objects.get()
        student = self.make_user('student@tek-up.de', STUDENT)
        for who in ('student', 'visitor'):
            if who == 'student':
                self.sign_in(student)
            else:
                self.client.logout()
                self.client.get('/api/auth/csrf/')
            with self.subTest(who=who):
                self.assertEqual(self.upload(image()).status_code, 403)
                self.assertEqual(self.post(f'{URL}{n.id}/delete/').status_code, 403)
        self.assertEqual(NewsImage.objects.count(), 1)

    # --- demo data ---

    def test_seed_news_restores_missing_file(self):
        # Ancienne installation : la ligne existe mais le fichier n'est pas (encore) dans le bucket.
        call_command('seed_news', stdout=StringIO())
        row = NewsImage.objects.order_by('id').first()
        default_storage.delete(row.image.name)
        self.assertFalse(default_storage.exists(row.image.name))
        call_command('seed_news', stdout=StringIO())
        self.assertTrue(default_storage.exists(row.image.name))
        self.assertEqual(NewsImage.objects.count(), 8)

    def test_seed_news_is_idempotent(self):
        call_command('seed_news', stdout=StringIO())
        call_command('seed_news', stdout=StringIO())
        self.assertEqual(NewsImage.objects.count(), 8)
        for n in NewsImage.objects.all():
            self.assertTrue(default_storage.exists(n.image.name))
            self.assertTrue(n.image.name.startswith('news/'))
        dates = list(NewsImage.objects.values_list('uploaded_at', flat=True))
        self.assertEqual(len(set(dates)), 8)


    def test_seed_news_skips_non_images(self):
        # Windows Explorer drops Thumbs.db / desktop.ini into image folders: they must not become news images.
        seed_dir = Path(tempfile.mkdtemp(prefix='news-seed-'))
        try:
            (seed_dir / 'photo.jpg').write_bytes(JPEG + b'\x00' * 10)
            (seed_dir / 'Thumbs.db').write_bytes(b'junk')
            (seed_dir / 'desktop.ini').write_text('[.ShellClassInfo]')
            with patch('news.management.commands.seed_news.SEED_DIR', seed_dir):
                call_command('seed_news', stdout=StringIO())
            self.assertEqual([n.name for n in NewsImage.objects.all()], ['photo.jpg'])
        finally:
            shutil.rmtree(seed_dir, ignore_errors=True)


class MediaSettingsTests(SimpleTestCase):
    def test_public_files_link_to_the_media_bucket(self):
        from storages.backends.s3 import S3Storage

        media = S3Storage(**settings.S3_STORAGES['default']['OPTIONS'])
        self.assertEqual(media.url('news/a.png'), f'{settings.S3_PUBLIC_URL}/tekup-media/news/a.png')

    def test_course_files_are_in_the_private_bucket(self):
        options = settings.S3_STORAGES['courses']['OPTIONS']
        self.assertEqual(options['bucket_name'], 'tekup-courses')
        self.assertNotIn('custom_domain', options)  # jamais d'URL publique pour les vidéos
