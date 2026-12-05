import base64
from datetime import timedelta

import pyotp
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient, APITestCase
from django.utils import timezone

from . import totp
from .models import Authenticator, User


def make_user(email='sam@tek-up.de'):
    return User.objects.create_user(email, 'blue-falcon-42', first_name='Sam', last_name='Test')


def confirmed_authenticator(user):
    """Authenticator déjà confirmé (pour les tests qui n'ont pas besoin du parcours d'installation)."""
    return Authenticator.objects.create(user=user, secret=pyotp.random_base32(), confirmed_at=timezone.now())


def code_at(auth, when):
    return pyotp.TOTP(auth.secret).at(when)


class TotpServiceTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_start_setup_reuses_unconfirmed_secret(self):
        first = totp.start_setup(self.user)
        second = totp.start_setup(self.user)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(first.secret, second.secret)
        self.assertEqual(len(first.secret), 32)
        self.assertIsNone(second.confirmed_at)

    def test_payload_has_qr_data_uri_and_otpauth_label(self):
        auth = totp.start_setup(self.user)
        payload = totp.setup_payload(auth)
        self.assertEqual(payload['email'], 'sam@tek-up.de')
        self.assertEqual(payload['secret'], auth.secret)
        prefix = 'data:image/svg+xml;base64,'
        self.assertTrue(payload['qrSvg'].startswith(prefix))
        self.assertIn(b'<svg', base64.b64decode(payload['qrSvg'][len(prefix):]))
        expected = pyotp.TOTP(auth.secret).provisioning_uri(name='sam@tek-up.de', issuer_name=totp.ISSUER)
        self.assertEqual(totp.provisioning_uri(auth), expected)
        self.assertIn('issuer=TEK-UP%20Certified%20Students', expected)

    def test_check_code_accepts_current_and_neighbour_steps(self):
        now = timezone.now()
        for offset in (0, -30, 30):
            with self.subTest(offset=offset):
                Authenticator.objects.filter(user=self.user).delete()
                auth = totp.start_setup(self.user)
                self.assertEqual(totp.check_code(auth, code_at(auth, now + timedelta(seconds=offset)), now=now), 'ok')

    def test_check_code_rejects_older_steps(self):
        now = timezone.now()
        auth = totp.start_setup(self.user)
        self.assertEqual(totp.check_code(auth, code_at(auth, now - timedelta(seconds=90)), now=now), 'wrong')

    def test_check_code_strips_spaces(self):
        now = timezone.now()
        auth = totp.start_setup(self.user)
        code = code_at(auth, now)
        self.assertEqual(totp.check_code(auth, f'{code[:3]} {code[3:]}', now=now), 'ok')

    def test_code_cannot_be_reused(self):
        now = timezone.now()
        auth = totp.start_setup(self.user)
        code = code_at(auth, now)
        self.assertEqual(totp.check_code(auth, code, now=now), 'ok')
        self.assertEqual(totp.check_code(auth, code, now=now), 'wrong')

    def test_five_wrong_codes_lock_for_fifteen_minutes(self):
        now = timezone.now()
        auth = totp.start_setup(self.user)
        wrong = '000000' if code_at(auth, now) != '000000' else '111111'
        for _ in range(totp.MAX_ATTEMPTS):
            self.assertEqual(totp.check_code(auth, wrong, now=now), 'wrong')
        self.assertEqual(totp.check_code(auth, code_at(auth, now), now=now), 'locked')
        later = now + timedelta(minutes=totp.LOCK_MINUTES, seconds=1)
        self.assertEqual(totp.check_code(auth, code_at(auth, later), now=later), 'ok')
        auth.refresh_from_db()
        self.assertEqual(auth.failed_attempts, 0)

    def test_non_digit_code_is_wrong_and_counted(self):
        auth = totp.start_setup(self.user)
        self.assertEqual(totp.check_code(auth, 'abcdef'), 'wrong')
        auth.refresh_from_db()
        self.assertEqual(auth.failed_attempts, 1)

    def test_has_confirmed(self):
        self.assertFalse(totp.has_confirmed(self.user))
        totp.start_setup(self.user)
        self.assertFalse(totp.has_confirmed(self.user))
        Authenticator.objects.filter(user=self.user).update(confirmed_at=timezone.now())
        self.assertTrue(totp.has_confirmed(User.objects.get(pk=self.user.pk)))


REGISTER = '/api/auth/register/'
SETUP = '/api/auth/authenticator/setup/'
CONFIRM = '/api/auth/authenticator/confirm/'
ME = '/api/auth/me/'
SIGNUP = {'firstname': 'Sam', 'lastname': 'Test', 'email': 'Sam@Tek-Up.de', 'password': 'blue-falcon-42'}
WRONG_CODE = 'That code is not correct. Check the app and try again.'
LOCKED = 'Too many attempts. Try again in 15 minutes.'
EXPIRED = 'Your setup session has expired. Sign in to continue.'


class ApiCase(APITestCase):
    def setUp(self):
        cache.clear()  # the per-IP throttle lives in the cache
        self.client = self.new_client()

    def new_client(self):
        client = APIClient(enforce_csrf_checks=True)
        client.get('/api/auth/csrf/')
        return client

    def post(self, url, data=None, client=None):
        client = client or self.client
        token = client.cookies['csrftoken'].value
        return client.post(url, data or {}, format='json', HTTP_X_CSRFTOKEN=token)

    def wrong_code(self, secret):
        return '000000' if pyotp.TOTP(secret).now() != '000000' else '111111'


class SignupSetupTests(ApiCase):
    def register(self):
        r = self.post(REGISTER, SIGNUP)
        self.assertEqual(r.status_code, 201)
        return r.data['setup']['secret']

    def test_confirm_with_valid_code_signs_in(self):
        secret = self.register()
        r = self.post(CONFIRM, {'code': pyotp.TOTP(secret).now()})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['email'], 'sam@tek-up.de')
        self.assertEqual(self.client.get(ME).data['email'], 'sam@tek-up.de')
        self.assertIsNotNone(Authenticator.objects.get(user__email='sam@tek-up.de').confirmed_at)
        self.assertNotIn('pending_setup_user', self.client.session)

    def test_confirm_with_wrong_code(self):
        secret = self.register()
        r = self.post(CONFIRM, {'code': self.wrong_code(secret)})
        self.assertEqual((r.status_code, r.data['detail']), (400, WRONG_CODE))
        self.assertEqual(self.client.get(ME).status_code, 403)

    def test_confirm_without_pending_setup(self):
        r = self.post(CONFIRM, {'code': '123456'})
        self.assertEqual((r.status_code, r.data['detail']), (400, EXPIRED))

    def test_confirm_locked_after_five_wrong_codes(self):
        secret = self.register()
        for _ in range(totp.MAX_ATTEMPTS):
            self.post(CONFIRM, {'code': self.wrong_code(secret)})
        r = self.post(CONFIRM, {'code': pyotp.TOTP(secret).now()})
        self.assertEqual((r.status_code, r.data['detail']), (400, LOCKED))

    def test_setup_get_returns_pending_or_404(self):
        secret = self.register()
        r = self.client.get(SETUP)
        self.assertEqual((r.status_code, r.data['setup']['secret']), (200, secret))
        self.assertEqual(self.new_client().get(SETUP).status_code, 404)

    def test_confirm_is_throttled_per_ip(self):
        codes = [self.post(CONFIRM, {'code': '123456'}).status_code for _ in range(11)]
        self.assertEqual(codes[:10], [400] * 10)
        self.assertEqual(codes[10], 429)
