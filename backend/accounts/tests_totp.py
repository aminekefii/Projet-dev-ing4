import base64
from datetime import timedelta

import pyotp
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient, APITestCase
from django.utils import timezone

from . import totp, views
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


LOGIN = '/api/auth/login/'
NEEDS_SETUP = 'Set up your authenticator app to finish signing in.'


class LoginSetupTests(ApiCase):
    def setUp(self):
        super().setUp()
        self.student = make_user('user1@tek-up.de')
        self.student.groups.add(Group.objects.get(name='student'))

    def login(self, email='user1@tek-up.de', password='blue-falcon-42'):
        return self.post(LOGIN, {'email': email, 'password': password})

    def test_student_without_authenticator_gets_setup(self):
        r = self.login()
        self.assertEqual((r.status_code, r.data['detail']), (409, NEEDS_SETUP))
        self.assertEqual(r.data['setup']['email'], 'user1@tek-up.de')
        self.assertEqual(self.client.get(ME).status_code, 403)
        r = self.post(CONFIRM, {'code': pyotp.TOTP(r.data['setup']['secret']).now()})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get(ME).status_code, 200)

    def test_login_reuses_unconfirmed_secret(self):
        first = self.login().data['setup']['secret']
        self.assertEqual(self.login().data['setup']['secret'], first)

    def test_student_with_authenticator_signs_in(self):
        confirmed_authenticator(self.student)
        self.assertEqual(self.login().status_code, 200)

    def test_admin_group_and_superuser_sign_in_without_authenticator(self):
        staff = make_user('staff@tek-up.de')
        staff.groups.add(Group.objects.get(name='admin'))
        self.assertEqual(self.login('staff@tek-up.de').status_code, 200)
        User.objects.create_superuser('root@tek-up.de', 'blue-falcon-42')
        client = self.new_client()
        r = self.post(LOGIN, {'email': 'root@tek-up.de', 'password': 'blue-falcon-42'}, client=client)
        self.assertEqual(r.status_code, 200)

    def test_wrong_password_still_401_without_setup_hint(self):
        r = self.login(password='wrong')
        self.assertEqual(r.status_code, 401)
        self.assertNotIn('setup', r.data)


RESET = '/api/auth/password-reset/'
RESET_FAILED = 'The email or code is not correct.'
RESET_OK = 'Password changed. Sign in with your new password.'
NEW_PASSWORD = 'green-otter-77'


class PasswordResetTests(ApiCase):
    def setUp(self):
        super().setUp()
        self.student = make_user('user1@tek-up.de')
        self.student.groups.add(Group.objects.get(name='student'))
        self.auth = confirmed_authenticator(self.student)

    def code(self):
        return pyotp.TOTP(self.auth.secret).now()

    def reset(self, email='user1@tek-up.de', code=None, password=NEW_PASSWORD):
        return self.post(RESET, {'email': email, 'code': code if code is not None else self.code(),
                                 'password': password})

    def password_is(self, password):
        return User.objects.get(pk=self.student.pk).check_password(password)

    def test_reset_with_valid_code_changes_password(self):
        r = self.reset()
        self.assertEqual((r.status_code, r.data['message']), (200, RESET_OK))
        self.assertTrue(self.password_is(NEW_PASSWORD))
        self.assertFalse(self.password_is('blue-falcon-42'))
        self.assertEqual(self.client.get(ME).status_code, 403)

    def test_reset_with_upper_case_email(self):
        self.assertEqual(self.reset(email='USER1@Tek-Up.de').status_code, 200)

    def test_reset_generic_error_cases(self):
        nobody = self.reset(email='nobody@tek-up.de')
        wrong = self.reset(code=self.wrong_code(self.auth.secret))
        bare = make_user('bare@tek-up.de')
        no_app = self.reset(email='bare@tek-up.de')
        suspended = make_user('gone@tek-up.de')
        gone_auth = confirmed_authenticator(suspended)
        User.objects.filter(pk=suspended.pk).update(is_active=False)
        inactive = self.reset(email='gone@tek-up.de', code=pyotp.TOTP(gone_auth.secret).now())
        for r in (nobody, wrong, no_app, inactive):
            self.assertEqual((r.status_code, r.data['detail']), (400, RESET_FAILED))
        self.assertTrue(self.password_is('blue-falcon-42'))
        self.assertTrue(User.objects.get(pk=bare.pk).check_password('blue-falcon-42'))
        self.assertTrue(User.objects.get(pk=suspended.pk).check_password('blue-falcon-42'))

    def test_reset_code_cannot_be_reused(self):
        code = self.code()
        self.assertEqual(self.reset(code=code).status_code, 200)
        r = self.reset(code=code, password='red-panda-55')
        self.assertEqual((r.status_code, r.data['detail']), (400, RESET_FAILED))
        self.assertTrue(self.password_is(NEW_PASSWORD))

    def test_reset_weak_password_is_refused_before_the_code(self):
        code = self.code()
        r = self.reset(code=code, password='123')
        self.assertEqual(r.status_code, 400)
        self.assertIn('too short', r.data['detail'])
        self.assertEqual(self.reset(code=code).status_code, 200)

    def test_reset_locked_after_five_wrong_codes(self):
        for _ in range(totp.MAX_ATTEMPTS):
            self.reset(code=self.wrong_code(self.auth.secret))
        r = self.reset()
        self.assertEqual((r.status_code, r.data['detail']), (400, RESET_FAILED))
        self.assertTrue(self.password_is('blue-falcon-42'))

    def test_reset_ends_other_sessions(self):
        other = APIClient()
        other.force_login(self.student)
        self.assertEqual(other.get(ME).status_code, 200)
        self.assertEqual(self.reset().status_code, 200)
        self.assertEqual(other.get(ME).status_code, 403)


class ReviewFixTests(ApiCase):
    """Final review: per-IP limit behind nginx, concurrent codes, expiring setup, admin add form."""

    def test_throttle_uses_the_address_nginx_adds(self):
        # nginx appends the real address last; whatever the client put before it must not change the bucket.
        codes = [self.client.post(CONFIRM, {'code': '123456'}, format='json',
                                  HTTP_X_CSRFTOKEN=self.client.cookies['csrftoken'].value,
                                  HTTP_X_FORWARDED_FOR=f'{i}.1.1.1, 10.0.0.9').status_code for i in range(11)]
        self.assertEqual(codes[10], 429)

    def test_same_code_from_two_stale_copies_is_accepted_once(self):
        user = make_user('race@tek-up.de')
        auth = confirmed_authenticator(user)
        first, second = Authenticator.objects.get(pk=auth.pk), Authenticator.objects.get(pk=auth.pk)
        code = pyotp.TOTP(auth.secret).now()
        self.assertEqual(totp.check_code(first, code), 'ok')
        self.assertEqual(totp.check_code(second, code), 'wrong')

    def test_wrong_codes_from_stale_copies_all_count(self):
        user = make_user('race@tek-up.de')
        auth = confirmed_authenticator(user)
        copies = [Authenticator.objects.get(pk=auth.pk) for _ in range(3)]
        for copy in copies:
            totp.check_code(copy, 'abcdef')
        auth.refresh_from_db()
        self.assertEqual(auth.failed_attempts, 3)

    def test_pending_setup_expires(self):
        r = self.post(REGISTER, SIGNUP)
        secret = r.data['setup']['secret']
        session = self.client.session
        session[views.PENDING]['at'] -= (views.SETUP_MINUTES * 60 + 1)
        session.save()
        self.assertEqual(self.client.get(SETUP).status_code, 404)
        r = self.post(CONFIRM, {'code': pyotp.TOTP(secret).now()})
        self.assertEqual((r.status_code, r.data['detail']), (400, EXPIRED))

    def test_successful_sign_in_drops_an_abandoned_setup(self):
        student = make_user('left@tek-up.de')
        student.groups.add(Group.objects.get(name='student'))
        self.assertEqual(self.post('/api/auth/login/', {'email': 'left@tek-up.de', 'password': 'blue-falcon-42'}).status_code, 409)
        User.objects.create_superuser('root@tek-up.de', 'blue-falcon-42')
        self.assertEqual(self.post('/api/auth/login/', {'email': 'root@tek-up.de', 'password': 'blue-falcon-42'}).status_code, 200)
        self.assertEqual(self.client.get(SETUP).status_code, 404)

    def test_starting_a_setup_changes_the_session_key(self):
        session = self.client.session
        session['visited'] = True
        session.save()
        before = self.client.cookies['sessionid'].value
        self.post(REGISTER, SIGNUP)
        self.assertNotEqual(self.client.cookies['sessionid'].value, before)

    def test_admin_cannot_add_an_authenticator_by_hand(self):
        from django.contrib import admin
        from django.test import RequestFactory
        from .admin import AuthenticatorAdmin
        request = RequestFactory().get('/')
        request.user = User.objects.create_superuser('root@tek-up.de', 'blue-falcon-42')
        self.assertFalse(AuthenticatorAdmin(Authenticator, admin.site).has_add_permission(request))

    def test_throttle_counter_is_shared_by_all_workers(self):
        # gunicorn runs 3 processes: a per-process memory cache would allow about 30 tries a minute.
        from django.conf import settings
        self.assertEqual(settings.CACHES['default']['BACKEND'], 'django.core.cache.backends.db.DatabaseCache')
