from datetime import timedelta

from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import ADMIN, STUDENT, User
from contact.models import ContactMessage
from courses.models import Certification, Enrolment
from vouchers.models import APPROVED, PENDING, REJECTED, VoucherRequest
from whitetest.models import QUESTION_COUNT, Attempt

DASHBOARD = '/api/stats/dashboard/'
ADMIN_DASHBOARD = '/api/stats/admin-dashboard/'
ADMIN_STATS = '/api/stats/admin/'


def make_user(email, group, first_name=''):
    user = User.objects.create_user(email=email, password='blue-falcon-42', first_name=first_name, last_name='Test')
    user.groups.add(Group.objects.get(name=group))
    return user


def make_cert(code):
    return Certification.objects.create(code=code, name=f'{code} course', provider='Test', category='technical')


def enrol(user, cert, progress, status='in_progress'):
    return Enrolment.objects.create(user=user, certification=cert, progress=progress, status=status)


def passed_attempt(user, cert):
    return Attempt.objects.create(user=user, certification=cert, submitted_at=timezone.now(), correct_count=QUESTION_COUNT,
                                  passed=True)


class StatsApiTests(APITestCase):
    def setUp(self):
        self.s = make_user('s@x.de', STUDENT, first_name='Sarra')
        self.t = make_user('t@x.de', STUDENT)
        self.admin = make_user('boss@x.de', ADMIN, first_name='Boss')
        self.a, self.b, self.c, self.d = (make_cert(code) for code in 'ABCD')
        enrol(self.s, self.a, 100, 'earned')
        enrol(self.s, self.b, 100)
        passed_attempt(self.s, self.b)
        enrol(self.s, self.c, 100)
        enrol(self.s, self.d, 40)
        enrol(self.t, self.b, 100)
        passed_attempt(self.t, self.b)
        enrol(self.admin, self.a, 100, 'earned')
        VoucherRequest.objects.create(user=self.s, certification=self.b, status=PENDING)
        VoucherRequest.objects.create(user=self.t, certification=self.b, status=APPROVED)
        VoucherRequest.objects.create(user=self.s, certification=self.a, status=REJECTED)
        for status in ('unread', 'unread', 'read'):
            ContactMessage.objects.create(name='N', surname='S', email='n@x.de', message='Hi', status=status)

    def get(self, user, url):
        self.client.force_authenticate(user)
        return self.client.get(url)

    # --- student ---

    def test_student_dashboard_counts_own_enrolments(self):
        r = self.get(self.s, DASHBOARD)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {'displayName': 'Sarra', 'email': 's@x.de', 'earned': 1, 'inProgress': 3,
                                    'examReady': 1})

    def test_display_name_falls_back_to_email(self):
        r = self.get(self.t, DASHBOARD)
        self.assertEqual(r.json(), {'displayName': 't', 'email': 't@x.de', 'earned': 0, 'inProgress': 1,
                                    'examReady': 1})

    def test_exam_ready_counts_expired_passing_attempt(self):
        attempt = Attempt.objects.create(user=self.s, certification=self.c)
        for i in range(QUESTION_COUNT):
            attempt.items.create(position=i, text='Q', choice_a='a', choice_b='b', choice_c='c', choice_d='d',
                                 correct='B', answer='B')
        Attempt.objects.filter(pk=attempt.pk).update(started_at=timezone.now() - timedelta(seconds=601))
        self.assertEqual(self.get(self.s, DASHBOARD).json()['examReady'], 2)

    def test_earned_at_100_with_pass_is_not_ready(self):
        passed_attempt(self.s, self.a)
        self.assertEqual(self.get(self.s, DASHBOARD).json()['examReady'], 1)

    # --- admin ---

    def test_admin_dashboard(self):
        r = self.get(self.admin, ADMIN_DASHBOARD)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {'pendingVouchers': 1, 'students': 2, 'enrolments': 6, 'unreadMessages': 2})

    def test_admin_stats(self):
        r = self.get(self.admin, ADMIN_STATS)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        top = body.pop('top')
        self.assertEqual(body, {'students': 2, 'catalogSize': 4, 'enrolments': 6, 'inProgress': 4, 'earned': 2,
                                'examReady': 2, 'vouchers': 3, 'pendingVouchers': 1})
        self.assertEqual([(row['code'], row['count'], row['barPct']) for row in top],
                         [('A', 2, 100), ('B', 2, 100), ('C', 1, 50), ('D', 1, 50)])
        self.assertEqual(top[0], {'code': 'A', 'name': 'A course', 'provider': 'Test', 'count': 2, 'barPct': 100})

    def test_admin_stats_counts_expired_passing_attempt(self):
        attempt = Attempt.objects.create(user=self.s, certification=self.c)
        for i in range(QUESTION_COUNT):
            attempt.items.create(position=i, text='Q', choice_a='a', choice_b='b', choice_c='c', choice_d='d',
                                 correct='B', answer='B')
        Attempt.objects.filter(pk=attempt.pk).update(started_at=timezone.now() - timedelta(seconds=601))
        self.assertEqual(self.get(self.admin, ADMIN_STATS).json()['examReady'], 3)

    def test_top_limited_to_five_includes_zero_enrolment_certs(self):
        make_cert('E')
        make_cert('F')
        top = self.get(self.admin, ADMIN_STATS).json()['top']
        self.assertEqual([row['code'] for row in top], ['A', 'B', 'C', 'D', 'E'])
        self.assertEqual(top[4]['count'], 0)
        self.assertEqual(top[4]['barPct'], 0)

    def test_top_with_no_enrolments_has_zero_bars(self):
        Enrolment.objects.all().delete()
        top = self.get(self.admin, ADMIN_STATS).json()['top']
        self.assertEqual([(row['count'], row['barPct']) for row in top], [(0, 0)] * 4)

    # --- access ---

    def test_student_gets_403_on_admin_endpoints(self):
        for url in (ADMIN_DASHBOARD, ADMIN_STATS):
            self.assertEqual(self.get(self.s, url).status_code, 403)

    def test_admin_gets_403_on_student_dashboard(self):
        self.assertEqual(self.get(self.admin, DASHBOARD).status_code, 403)

    def test_visitor_is_refused_everywhere(self):
        for url in (DASHBOARD, ADMIN_DASHBOARD, ADMIN_STATS):
            self.assertIn(self.client.get(url).status_code, (401, 403))

    def test_superuser_is_not_a_student(self):
        User.objects.create_superuser(email='root@x.de', password='blue-falcon-42', first_name='R', last_name='T')
        self.assertEqual(self.get(self.admin, ADMIN_DASHBOARD).json()['students'], 2)


class BarTests(APITestCase):
    def test_bar_pct_rounds_halves_up(self):
        from .services import bar_pct

        # Comme Math.round dans l'ancienne version : 12,5 % -> 13, 2,5 % -> 3.
        self.assertEqual(bar_pct(1, 8), 13)
        self.assertEqual(bar_pct(1, 40), 3)
        self.assertEqual(bar_pct(0, 1), 0)
        self.assertEqual(bar_pct(4, 4), 100)
