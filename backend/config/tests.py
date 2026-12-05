import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

from config.settings import env_bool, env_list

BACKEND_DIR = Path(__file__).resolve().parent.parent


class EnvHelpersTests(SimpleTestCase):
    def test_env_bool(self):
        for raw, expected in [('true', True), ('1', True), ('Yes', True), ('false', False), ('0', False), ('', False)]:
            with self.subTest(raw=raw):
                os.environ['TEST_ENV_BOOL'] = raw
                self.assertIs(env_bool('TEST_ENV_BOOL', default=not expected), expected)
        del os.environ['TEST_ENV_BOOL']
        self.assertIs(env_bool('TEST_ENV_BOOL', default=True), True)

    def test_env_list(self):
        os.environ['TEST_ENV_LIST'] = 'localhost, 127.0.0.1 ,,example.com'
        self.assertEqual(env_list('TEST_ENV_LIST', []), ['localhost', '127.0.0.1', 'example.com'])
        del os.environ['TEST_ENV_LIST']
        self.assertEqual(env_list('TEST_ENV_LIST', ['x']), ['x'])


class SecretKeyTests(SimpleTestCase):
    def run_check(self, **env):
        clean = {k: v for k, v in os.environ.items() if not k.startswith(('DJANGO_', 'POSTGRES_'))}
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
        result = self.run_check(DJANGO_DEBUG='false', DJANGO_ALLOWED_HOSTS='localhost', DJANGO_SECRET_KEY='x' * 50)
        self.assertEqual(result.returncode, 0, result.stderr)


class StorageSetupTests(SimpleTestCase):
    def run_setup(self, head_error):
        from io import StringIO
        from unittest import mock

        from botocore.exceptions import ClientError
        from django.core.management import call_command

        client = mock.Mock()
        if head_error:
            client.head_bucket.side_effect = ClientError({'Error': {'Code': '404'}}, 'HeadBucket')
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

    def test_test_run_uses_in_memory_storage(self):
        from django.core.files.storage import InMemoryStorage, storages

        self.assertIsInstance(storages['default'], InMemoryStorage)
        self.assertIsInstance(storages['courses'], InMemoryStorage)
