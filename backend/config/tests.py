import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

from config.settings import env_bool, env_list

BACKEND_DIR = Path(__file__).resolve().parent.parent


class EnvHelpersTests(SimpleTestCase):
    # patch.dict remet os.environ comme avant, même si le test échoue.
    def test_env_bool(self):
        from unittest import mock

        for raw, expected in [('true', True), ('1', True), ('Yes', True), ('false', False), ('0', False), ('', False)]:
            with self.subTest(raw=raw), mock.patch.dict(os.environ, {'TEST_ENV_BOOL': raw}):
                self.assertIs(env_bool('TEST_ENV_BOOL', default=not expected), expected)
        self.assertIs(env_bool('TEST_ENV_BOOL', default=True), True)

    def test_env_list(self):
        from unittest import mock

        with mock.patch.dict(os.environ, {'TEST_ENV_LIST': 'localhost, 127.0.0.1 ,,example.com'}):
            self.assertEqual(env_list('TEST_ENV_LIST', []), ['localhost', '127.0.0.1', 'example.com'])
        self.assertEqual(env_list('TEST_ENV_LIST', ['x']), ['x'])


class SecretKeyTests(SimpleTestCase):
    def run_check(self, **env):
        clean = {k: v for k, v in os.environ.items() if not k.startswith(('DJANGO_', 'POSTGRES_', 'S3_'))}
        return subprocess.run(
            [sys.executable, 'manage.py', 'check'], cwd=BACKEND_DIR, env={**clean, **env},
            capture_output=True, text=True,
        )

    def test_debug_off_without_secret_key_refuses_to_start(self):
        result = self.run_check(DJANGO_DEBUG='false', DJANGO_ALLOWED_HOSTS='localhost')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('DJANGO_SECRET_KEY', result.stderr)

    def test_debug_off_with_example_secret_key_refuses_to_start(self):
        # The value shipped in .env.example is public: signing with it would let anyone forge sessions.
        result = self.run_check(
            DJANGO_DEBUG='false', DJANGO_ALLOWED_HOSTS='localhost',
            DJANGO_SECRET_KEY='change-me-to-a-long-random-string',
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('DJANGO_SECRET_KEY', result.stderr)

    def test_debug_off_with_secret_key_starts(self):
        result = self.run_check(DJANGO_DEBUG='false', DJANGO_ALLOWED_HOSTS='localhost', DJANGO_SECRET_KEY='x' * 50,
                                S3_ACCESS_KEY_ID='k' * 20, S3_SECRET_ACCESS_KEY='s' * 40)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_debug_off_without_s3_keys_refuses_to_start(self):
        # Les clés de dev par défaut sont publiques (dans le code) : avec elles, tout le bucket privé serait lisible.
        result = self.run_check(DJANGO_DEBUG='false', DJANGO_ALLOWED_HOSTS='localhost', DJANGO_SECRET_KEY='x' * 50)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('S3_ACCESS_KEY_ID', result.stderr)

    def test_debug_off_with_example_s3_keys_refuses_to_start(self):
        result = self.run_check(DJANGO_DEBUG='false', DJANGO_ALLOWED_HOSTS='localhost', DJANGO_SECRET_KEY='x' * 50,
                                S3_ACCESS_KEY_ID='change-me-access-key', S3_SECRET_ACCESS_KEY='change-me-secret-key')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('S3_ACCESS_KEY_ID', result.stderr)


class StorageSetupTests(SimpleTestCase):
    def run_setup(self, head_error, tweak=None):
        from io import StringIO
        from unittest import mock

        from botocore.exceptions import ClientError
        from django.core.management import call_command

        client = mock.Mock()
        if head_error:
            client.head_bucket.side_effect = ClientError({'Error': {'Code': '404'}}, 'HeadBucket')
        if tweak:
            tweak(client)
        out = StringIO()
        with mock.patch('config.management.commands.setup_storage.s3_client', return_value=client):
            call_command('setup_storage', stdout=out)
        return client, out.getvalue()

    def test_setup_creates_missing_buckets(self):
        client, out = self.run_setup(head_error=True)
        created = [c.kwargs['Bucket'] for c in client.create_bucket.call_args_list]
        self.assertEqual(created, ['tekup-media', 'tekup-courses'])
        self.assertIn('created  tekup-media', out)

    def test_setup_is_idempotent(self):
        client, out = self.run_setup(head_error=False)
        client.create_bucket.assert_not_called()
        self.assertIn('exists   tekup-courses', out)

    def test_setup_makes_media_objects_public_without_listing(self):
        import json

        client, out = self.run_setup(head_error=True)
        client.put_bucket_policy.assert_called_once()
        kwargs = client.put_bucket_policy.call_args.kwargs
        self.assertEqual(kwargs['Bucket'], 'tekup-media')
        statements = json.loads(kwargs['Policy'])['Statement']
        self.assertEqual([(st['Effect'], st['Principal'], st['Action'], st['Resource']) for st in statements],
                         [('Allow', '*', 's3:GetObject', 'arn:aws:s3:::tekup-media/*')])

    def test_setup_does_not_create_a_bucket_it_cannot_read(self):
        from botocore.exceptions import ClientError

        def forbidden(client):
            client.head_bucket.side_effect = ClientError({'Error': {'Code': '403'}}, 'HeadBucket')
        with self.assertRaises(ClientError):
            self.run_setup(head_error=False, tweak=forbidden)

    def test_setup_survives_a_storage_without_bucket_policies(self):
        from botocore.exceptions import ClientError

        def rejecting(client):
            client.put_bucket_policy.side_effect = ClientError({'Error': {'Code': 'NotImplemented'}}, 'PutBucketPolicy')
        client, out = self.run_setup(head_error=False, tweak=rejecting)
        self.assertIn('policy', out)

    def test_test_run_uses_in_memory_storage(self):
        from django.core.files.storage import InMemoryStorage, storages

        self.assertIsInstance(storages['default'], InMemoryStorage)
        self.assertIsInstance(storages['courses'], InMemoryStorage)
