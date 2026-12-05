import base64
from datetime import timedelta

import pyotp
from django.test import TestCase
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
