from django.contrib.auth.models import Group
from rest_framework.test import APIClient, APITestCase

from .models import User

REGISTER = '/api/auth/register/'
LOGIN = '/api/auth/login/'
LOGOUT = '/api/auth/logout/'
ME = '/api/auth/me/'
CSRF = '/api/auth/csrf/'
VERIFY = '/api/auth/verify-password/'

VALID = {'firstname': 'Sam', 'lastname': 'Test', 'email': 'Sam@Tek-Up.de', 'password': 'blue-falcon-42'}


class AuthTests(APITestCase):
    def setUp(self):
        # Behave like the browser: CSRF is enforced, so fetch the cookie first.
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.get(CSRF)

    def post(self, url, data=None):
        # Read the cookie each time, like the browser: sign-in rotates the token.
        token = self.client.cookies['csrftoken'].value
        return self.client.post(url, data or {}, format='json', HTTP_X_CSRFTOKEN=token)

    def test_register_creates_student_and_returns_setup(self):
        r = self.post(REGISTER, VALID)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(set(r.data), {'setup'})
        self.assertEqual(set(r.data['setup']), {'email', 'qrSvg', 'secret'})
        self.assertEqual(r.data['setup']['email'], 'sam@tek-up.de')
        user = User.objects.get(email='sam@tek-up.de')
        self.assertTrue(user.groups.filter(name='student').exists())
        self.assertNotEqual(user.password, VALID['password'])  # stored hashed
        self.assertIsNone(user.authenticator.confirmed_at)
        self.assertEqual(self.client.get(ME).status_code, 403)  # not signed in before the code

    def test_register_rejects_duplicate_email_case_insensitively(self):
        self.post(REGISTER, VALID)
        self.post(LOGOUT)
        r = self.post(REGISTER, {**VALID, 'email': 'SAM@tek-up.de'})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data['detail'], 'An account with this email already exists.')

    def test_register_validates_fields(self):
        cases = [
            ({**VALID, 'firstname': ''}, 'firstname'),
            ({**VALID, 'email': 'nope'}, 'email'),
            ({**VALID, 'password': 'short'}, 'password'),
            ({**VALID, 'password': 'password'}, 'password'),  # too common
        ]
        for data, field in cases:
            r = self.post(REGISTER, data)
            self.assertEqual(r.status_code, 400, data)
            self.assertIn(field, r.data['errors'])
            self.assertTrue(r.data['detail'])
        self.assertFalse(User.objects.exists())

    def test_login_logout_flow(self):
        from .tests_totp import confirmed_authenticator

        confirmed_authenticator(User.objects.create_user('user1@tek-up.de', 'blue-falcon-42', first_name='User',
                                                         last_name='One'))
        self.assertEqual(self.client.get(ME).status_code, 403)

        r = self.post(LOGIN, {'email': 'USER1@tek-up.de', 'password': 'blue-falcon-42'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['email'], 'user1@tek-up.de')
        self.assertEqual(self.client.get(ME).status_code, 200)

        self.assertEqual(self.post(LOGOUT).status_code, 204)
        self.assertEqual(self.client.get(ME).status_code, 403)

    def test_login_rejects_wrong_password(self):
        User.objects.create_user('user1@tek-up.de', 'blue-falcon-42')
        r = self.post(LOGIN, {'email': 'user1@tek-up.de', 'password': 'wrong'})
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.data['detail'], 'Invalid email or password.')

    def test_verify_password(self):
        self.post(REGISTER, VALID)
        self.client.force_login(User.objects.get(email='sam@tek-up.de'))
        self.assertEqual(self.post(VERIFY, {'password': VALID['password']}).status_code, 204)
        self.assertEqual(self.post(VERIFY, {'password': 'wrong'}).status_code, 400)
        self.post(LOGOUT)
        self.assertEqual(self.post(VERIFY, {'password': VALID['password']}).status_code, 403)

    def test_post_without_csrf_token_is_refused(self):
        r = self.client.post(REGISTER, VALID, format='json')
        self.assertEqual(r.status_code, 403)
        self.assertFalse(User.objects.exists())

    def test_superuser_and_admin_group_have_admin_role(self):
        boss = User.objects.create_superuser('admin@tek-up.de', 'blue-falcon-42')
        self.assertEqual(boss.role, 'admin')
        staff = User.objects.create_user('staff@tek-up.de', 'blue-falcon-42')
        staff.groups.add(Group.objects.get(name='admin'))
        self.assertEqual(staff.role, 'admin')


# ---------- Profile ----------


from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile

from courses.models import Certification, Enrolment

PROFILE = '/api/auth/profile/'
PHOTO = '/api/auth/profile/photo/'
PASSWORD = 'blue-falcon-42'
PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 20
JPG = b'\xff\xd8\xff\xe0' + b'\x00' * 20
GIF = b'GIF89a' + b'\x00' * 20


class ProfileTests(APITestCase):
    def setUp(self):
        self.student = User.objects.create_user('stu@tek-up.de', PASSWORD, first_name='Stu', last_name='Dent')
        from .tests_totp import confirmed_authenticator
        confirmed_authenticator(self.student)  # students need it to sign in
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.get(CSRF)
        self.post(LOGIN, {'email': 'stu@tek-up.de', 'password': PASSWORD})

    def token(self):
        return self.client.cookies['csrftoken'].value

    def post(self, url, data=None):
        return self.client.post(url, data if data is not None else {}, format='json', HTTP_X_CSRFTOKEN=self.token())

    def upload(self, content, name='me.png'):
        file = SimpleUploadedFile(name, content)
        return self.client.post(PHOTO, {'photo': file}, format='multipart', HTTP_X_CSRFTOKEN=self.token())

    def test_get_without_profile_row(self):
        for i, status_ in enumerate(['earned', 'earned', 'in_progress']):
            cert = Certification.objects.create(code=f'C{i}', name=f'Cert {i}', provider='P', category='technical')
            Enrolment.objects.create(user=self.student, certification=cert, status=status_)
        r = self.client.get(PROFILE)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['user']['email'], 'stu@tek-up.de')
        self.assertEqual(r.data['studentId'], f'TU-{self.student.id:05d}')
        self.assertEqual((r.data['phone'], r.data['address'], r.data['photo']), ('', '', None))
        self.assertEqual(r.data['earnedCount'], 2)
        self.assertEqual(r.data['memberSince'], self.student.date_joined.year)

    def test_update_trims_and_saves(self):
        r = self.post(PROFILE, {'phone': '  +216 70 250 000 ', 'address': ' Tunis '})
        self.assertEqual((r.status_code, r.data['message']), (200, 'Profile saved.'))
        r = self.client.get(PROFILE)
        self.assertEqual((r.data['phone'], r.data['address']), ('+216 70 250 000', 'Tunis'))
        self.post(PROFILE, {'phone': '   ', 'address': ''})
        r = self.client.get(PROFILE)
        self.assertEqual((r.data['phone'], r.data['address']), ('', ''))

    def test_update_rejects_too_long(self):
        r = self.post(PROFILE, {'phone': '1' * 51, 'address': ''})
        self.assertEqual((r.status_code, r.data['detail']), (400, 'Phone number is too long (max 50 characters).'))
        r = self.post(PROFILE, {'phone': '', 'address': 'a' * 256})
        self.assertEqual((r.status_code, r.data['detail']), (400, 'Address is too long (max 255 characters).'))
        self.assertEqual(self.post(PROFILE, {'phone': '1' * 50, 'address': 'a' * 255}).status_code, 200)

    def test_update_rejects_non_object_body(self):
        self.post(PROFILE, {'phone': '123', 'address': 'Tunis'})
        r = self.post(PROFILE, ['phone'])
        self.assertEqual((r.status_code, r.data['detail']), (400, 'Could not save your profile. Please try again.'))
        self.assertEqual(self.client.get(PROFILE).data['phone'], '123')

    def test_update_missing_field_keeps_stored_value(self):
        self.post(PROFILE, {'phone': '123', 'address': 'Tunis'})
        self.assertEqual(self.post(PROFILE, {'phone': '456'}).status_code, 200)
        r = self.client.get(PROFILE)
        self.assertEqual((r.data['phone'], r.data['address']), ('456', 'Tunis'))

    def test_update_rejects_non_string_field(self):
        self.post(PROFILE, {'phone': '123', 'address': 'Tunis'})
        r = self.post(PROFILE, {'phone': 123, 'address': 'Tunis'})
        self.assertEqual((r.status_code, r.data['detail']), (400, 'Could not save your profile. Please try again.'))
        self.assertEqual(self.client.get(PROFILE).data['phone'], '123')

    def test_photo_file_removed_when_saving_profile_fails(self):
        from unittest import mock

        from django.db import DatabaseError

        from .models import Profile

        Profile.objects.get_or_create(user=self.student)
        with mock.patch.object(Profile, 'save', side_effect=DatabaseError('boom')):
            with self.assertRaises(DatabaseError):
                self.upload(PNG)
        self.assertEqual(default_storage.listdir('avatars')[1], [])

    def test_django_admin_cannot_upload_photos(self):
        from django.contrib import admin

        from .models import Profile

        self.assertIn('photo', admin.site._registry[Profile].readonly_fields)

    def test_photo_upload_and_replace_deletes_old(self):
        r = self.upload(PNG)
        self.assertEqual((r.status_code, r.data['message']), (200, 'Photo updated.'))
        self.student.refresh_from_db()
        first = self.student.profile.photo.name
        self.assertRegex(first, rf'^avatars/user_{self.student.id}_\d+_[0-9a-f]{{8}}\.png$')
        self.assertTrue(default_storage.exists(first))
        self.assertEqual(self.client.get(PROFILE).data['photo'], default_storage.url(first))

        self.upload(JPG, 'other.jpg')
        self.student.refresh_from_db()
        second = self.student.profile.photo.name
        self.assertTrue(second.endswith('.jpg'))
        self.assertFalse(default_storage.exists(first))

        default_storage.delete(second)  # old file already gone: still no error
        self.assertEqual(self.upload(PNG).status_code, 200)

    def test_photo_rejects_gif_and_fake(self):
        for content, name in [(GIF, 'me.gif'), (b'not an image at all', 'evil.png')]:
            with self.subTest(name=name):
                r = self.upload(content, name)
                self.assertEqual((r.status_code, r.data['detail']), (400, 'Unsupported format. Use JPG, PNG or WEBP.'))

    def test_photo_too_large(self):
        exact = PNG + b'\x00' * (5 * 1024 * 1024 - len(PNG))
        self.assertEqual(self.upload(exact).status_code, 200)
        r = self.upload(exact + b'\x00')
        self.assertEqual((r.status_code, r.data['detail']), (400, 'The file is too large (max 5 MB).'))

    def test_photo_missing_file(self):
        r = self.client.post(PHOTO, {}, format='multipart', HTTP_X_CSRFTOKEN=self.token())
        self.assertEqual((r.status_code, r.data['detail']), (400, 'Upload failed. Please try again.'))

    def test_only_students(self):
        User.objects.create_superuser('boss@tek-up.de', PASSWORD)
        self.post(LOGOUT)
        for method, url in [('get', PROFILE), ('post', PROFILE), ('post', PHOTO)]:
            with self.subTest(who='anonymous', url=url):
                r = self.client.get(url) if method == 'get' else self.post(url, {})
                self.assertEqual(r.status_code, 403)
        self.post(LOGIN, {'email': 'boss@tek-up.de', 'password': PASSWORD})
        for method, url in [('get', PROFILE), ('post', PROFILE), ('post', PHOTO)]:
            with self.subTest(who='admin', url=url):
                r = self.client.get(url) if method == 'get' else self.post(url, {})
                self.assertEqual((r.status_code, r.data['detail']), (403, 'You do not have access to this page.'))

    def test_deleting_student_deletes_photo(self):
        # A personal photo must not stay public once the account is gone.
        self.upload(PNG)
        self.student.refresh_from_db()
        name = self.student.profile.photo.name
        self.assertTrue(default_storage.exists(name))
        self.student.delete()
        self.assertFalse(default_storage.exists(name))
