from datetime import timedelta

from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from accounts.models import ADMIN, STUDENT, User

from .models import ContactMessage

PASSWORD = 'blue-falcon-42'
URL = '/api/messages/'
FORM = {'name': 'Sarra', 'surname': 'Ben Ali', 'email': 'sarra@example.com', 'message': 'Hello'}


class ContactTests(APITestCase):
    def setUp(self):
        # Like the browser: CSRF is checked, so fetch the cookie first.
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.get('/api/auth/csrf/')

    # --- helpers ---

    def make_user(self, email, role, first='Ali', last='Test'):
        user = User.objects.create_user(email=email, password=PASSWORD, first_name=first, last_name=last)
        user.groups.add(Group.objects.get(name=role))
        return user

    def sign_in(self, user):
        self.client.logout()
        self.client.force_login(user)
        self.client.get('/api/auth/csrf/')

    def sign_in_admin(self):
        self.sign_in(self.make_user('admin@tek-up.de', ADMIN))

    def post(self, url, data=None):
        token = self.client.cookies['csrftoken'].value
        return self.client.post(url, data if data is not None else {}, format='json', HTTP_X_CSRFTOKEN=token)

    def make_message(self, **extra):
        return ContactMessage.objects.create(**{**FORM, **extra})

    # --- contact form ---

    def test_visitor_sends_message(self):
        r = self.post(URL, {'name': ' Sarra ', 'surname': 'Ben Ali', 'email': 's@example.com', 'message': ' Hi '})
        self.assertEqual(r.status_code, 201)
        m = ContactMessage.objects.get()
        self.assertEqual((m.name, m.surname, m.email, m.message, m.status),
                         ('Sarra', 'Ben Ali', 's@example.com', 'Hi', 'unread'))

    def test_student_identity_comes_from_account(self):
        self.sign_in(self.make_user('student@tek-up.de', STUDENT))
        r = self.post(URL, {'name': 'X', 'surname': 'Y', 'email': 'x@x.com', 'message': 'Hi'})
        self.assertEqual(r.status_code, 201)
        m = ContactMessage.objects.get()
        self.assertEqual((m.name, m.surname, m.email), ('Ali', 'Test', 'student@tek-up.de'))

    def test_student_without_first_name_gets_fill_in_error(self):
        self.sign_in(self.make_user('student@tek-up.de', STUDENT, first=''))
        r = self.post(URL, FORM)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data['detail'], 'Please fill in all fields.')

    def test_validation(self):
        r = self.post(URL, {**FORM, 'message': '   '})
        self.assertEqual((r.status_code, r.data['detail']), (400, 'Please fill in all fields.'))
        r = self.post(URL, {**FORM, 'email': 'nope'})
        self.assertEqual((r.status_code, r.data['detail']), (400, 'Please enter a valid email address.'))
        r = self.post(URL, {})
        self.assertEqual((r.status_code, r.data['detail']), (400, 'Please fill in all fields.'))
        r = self.post(URL, {**FORM, 'message': 5})
        self.assertEqual(r.status_code, 400)
        self.assertFalse(ContactMessage.objects.exists())

    def test_non_object_body_is_400_not_500(self):
        for body in ([1, 2], 'abc', 5):
            with self.subTest(body=body):
                r = self.post(URL, body)
                self.assertEqual((r.status_code, r.data['detail']), (400, 'Please fill in all fields.'))
        self.assertFalse(ContactMessage.objects.exists())

    def test_lengths_are_cut(self):
        self.assertEqual(self.post(URL, {**FORM, 'name': 'a' * 150}).status_code, 201)
        self.assertEqual(len(ContactMessage.objects.get().name), 100)

    def test_csrf_required(self):
        r = self.client.post(URL, FORM, format='json')
        self.assertEqual(r.status_code, 403)
        self.assertFalse(ContactMessage.objects.exists())

    # --- admin inbox ---

    def test_admin_list_and_filter(self):
        old = self.make_message(status='read')
        ContactMessage.objects.filter(pk=old.pk).update(submitted_at=timezone.now() - timedelta(days=1))
        new = self.make_message()
        self.sign_in_admin()

        r = self.client.get(URL + '?filter=unread')
        self.assertEqual(r.status_code, 200)
        self.assertEqual([m['id'] for m in r.data['rows']], [new.id])
        self.assertEqual(r.data['counts'], {'all': 2, 'unread': 1, 'read': 1})

        r = self.client.get(URL + '?filter=bogus')
        self.assertEqual([m['id'] for m in r.data['rows']], [new.id, old.id])
        self.assertEqual(set(r.data['rows'][0]), {'id', 'name', 'surname', 'email', 'message', 'status', 'submittedAt'})

    def test_open_marks_read(self):
        m = self.make_message()
        self.sign_in_admin()
        r = self.client.get(f'{URL}{m.id}/')
        self.assertEqual((r.status_code, r.data['status']), (200, 'read'))
        m.refresh_from_db()
        self.assertEqual(m.status, 'read')
        r = self.client.get(f'{URL}999/')
        self.assertEqual((r.status_code, r.data['detail']), (404, 'Message not found.'))

    def test_mark_unread_and_delete(self):
        m = self.make_message(status='read')
        self.sign_in_admin()
        self.assertEqual(self.post(f'{URL}{m.id}/mark-unread/').status_code, 204)
        m.refresh_from_db()
        self.assertEqual(m.status, 'unread')
        self.assertEqual(self.post(f'{URL}{m.id}/delete/').status_code, 204)
        self.assertFalse(ContactMessage.objects.exists())
        self.assertEqual(self.post(f'{URL}999/delete/').status_code, 204)
        self.assertEqual(self.post(f'{URL}999/mark-unread/').status_code, 204)

    def test_admin_endpoints_need_admin(self):
        m = self.make_message()
        student = self.make_user('student@tek-up.de', STUDENT)
        for who in ('student', 'visitor'):
            if who == 'student':
                self.sign_in(student)
            else:
                self.client.logout()
                self.client.get('/api/auth/csrf/')
            with self.subTest(who=who):
                self.assertEqual(self.client.get(URL).status_code, 403)
                self.assertEqual(self.client.get(f'{URL}{m.id}/').status_code, 403)
                self.assertEqual(self.post(f'{URL}{m.id}/mark-unread/').status_code, 403)
                self.assertEqual(self.post(f'{URL}{m.id}/delete/').status_code, 403)
        m.refresh_from_db()
        self.assertEqual(m.status, 'unread')
