from django.contrib.auth.models import Group
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from accounts.models import ADMIN, STUDENT, User
from courses.models import Certification, Enrolment
from whitetest.models import Attempt, Question

from .models import APPROVED, EARNED, PENDING, REJECTED, VoucherRequest
from .services import ActionNotAllowed, VoucherGone, apply_action, request_voucher, state


class VoucherServicesTests(TestCase):
    # --- helpers ---

    def make_student(self, email='student@tek-up.de'):
        user = User.objects.create_user(email=email, password='blue-falcon-42')
        user.groups.add(Group.objects.get(name=STUDENT))
        return user

    def make_cert(self, code='PCAP'):
        return Certification.objects.create(code=code, name=code, provider='Test', category='technical')

    def make_enrolment(self, user, cert, progress=100, status='in_progress'):
        return Enrolment.objects.create(user=user, certification=cert, progress=progress, status=status)

    def setUp(self):
        self.user = self.make_student()
        self.cert = self.make_cert()
        self.enrolment = self.make_enrolment(self.user, self.cert)

    def make_voucher(self, status):
        return VoucherRequest.objects.create(user=self.user, certification=self.cert, status=status)

    # --- request ---

    def test_request_creates_pending(self):
        v = request_voucher(self.user, self.cert)
        self.assertEqual(v.status, PENDING)
        self.assertIsNotNone(v.requested_at)
        self.assertIsNone(v.decided_at)
        self.assertEqual(VoucherRequest.objects.count(), 1)

    def test_request_is_idempotent_for_pending_and_approved(self):
        for status in (PENDING, APPROVED):
            VoucherRequest.objects.all().delete()
            old = self.make_voucher(status)
            again = request_voucher(self.user, self.cert)
            self.assertEqual(again.pk, old.pk)
            again.refresh_from_db()
            self.assertEqual(again.status, status)
            self.assertEqual(again.requested_at, old.requested_at)

    def test_request_after_reject_goes_back_to_pending(self):
        old = self.make_voucher(REJECTED)
        old.decided_at = timezone.now()
        old.save()
        v = request_voucher(self.user, self.cert)
        v.refresh_from_db()
        self.assertEqual(v.status, PENDING)
        self.assertGreater(v.requested_at, old.requested_at)
        self.assertIsNone(v.decided_at)

    # --- state ---

    def test_state_is_earned_when_enrolment_earned(self):
        v = self.make_voucher(APPROVED)
        self.assertEqual(state(v), APPROVED)
        self.enrolment.status = 'earned'
        self.enrolment.save()
        self.assertEqual(state(v), EARNED)

    # --- actions ---

    def test_allowed_transitions(self):
        cases = [(PENDING, 'approve', APPROVED), (PENDING, 'reject', REJECTED),
                 (APPROVED, 'reset', PENDING), (REJECTED, 'reset', PENDING)]
        for start, action, end in cases:
            VoucherRequest.objects.all().delete()
            v = self.make_voucher(start)
            apply_action(v, action)
            v.refresh_from_db()
            self.assertEqual(v.status, end, (start, action))
            if end in (APPROVED, REJECTED):
                self.assertIsNotNone(v.decided_at)
            else:
                self.assertIsNone(v.decided_at)

        VoucherRequest.objects.all().delete()
        v = self.make_voucher(APPROVED)
        apply_action(v, 'earn')
        v.refresh_from_db()
        self.enrolment.refresh_from_db()
        self.assertEqual(v.status, APPROVED)
        self.assertEqual(self.enrolment.status, 'earned')
        self.assertIsNotNone(self.enrolment.earned_at)

    def test_forbidden_transitions(self):
        cases = [(APPROVED, 'approve'), (REJECTED, 'reject'), (PENDING, 'reset'), (PENDING, 'earn'),
                 (REJECTED, 'earn'), (APPROVED, 'reject'), (REJECTED, 'approve'), (PENDING, 'delete')]
        for start, action in cases:
            VoucherRequest.objects.all().delete()
            v = self.make_voucher(start)
            with self.assertRaises(ActionNotAllowed):
                apply_action(v, action)
            v.refresh_from_db()
            self.enrolment.refresh_from_db()
            self.assertEqual(v.status, start)
            self.assertEqual(self.enrolment.status, 'in_progress')

    def test_earned_is_final(self):
        v = self.make_voucher(APPROVED)
        self.enrolment.status = 'earned'
        self.enrolment.save()
        for action in ('approve', 'reject', 'reset', 'earn', 'delete'):
            with self.assertRaises(ActionNotAllowed):
                apply_action(v, action)

    def test_existing_request_not_rechecked(self):
        v = self.make_voucher(APPROVED)
        self.enrolment.progress = 50
        self.enrolment.save()
        apply_action(v, 'earn')
        self.enrolment.refresh_from_db()
        self.assertEqual(self.enrolment.status, 'earned')

    def test_earn_without_enrolment_not_allowed(self):
        v = self.make_voucher(APPROVED)
        self.enrolment.delete()
        with self.assertRaises(ActionNotAllowed):
            apply_action(v, 'earn')

    def test_deleted_voucher_raises_voucher_gone(self):
        v = self.make_voucher(PENDING)
        VoucherRequest.objects.filter(pk=v.pk).delete()
        with self.assertRaises(VoucherGone):
            apply_action(v, 'approve')


PASSWORD = 'blue-falcon-42'
NOT_ALLOWED = 'This request cannot be changed that way.'


class VoucherApiTests(APITestCase):
    def setUp(self):
        # Comme le navigateur : CSRF vérifié, donc on récupère le cookie d'abord.
        self.client = APIClient(enforce_csrf_checks=True)
        self.student = self.make_user('student@tek-up.de', STUDENT)
        self.admin = self.make_user('boss@tek-up.de', ADMIN)
        self.pcap = self.make_cert('PCAP', questions=5)
        self.enrolment = Enrolment.objects.create(user=self.student, certification=self.pcap, progress=100)
        self.pass_test(self.student, self.pcap)
        self.sign_in(self.student)

    # --- outils ---

    def make_user(self, email, role):
        user = User.objects.create_user(email=email, password=PASSWORD, first_name='Sarra', last_name='Ben Ali')
        user.groups.add(Group.objects.get(name=role))
        return user

    def make_cert(self, code, questions=5):
        cert = Certification.objects.create(code=code, name=code, provider='Test', category='technical')
        for i in range(questions):
            Question.objects.create(certification=cert, text=f'Q{i}', choice_a='a', choice_b='b', choice_c='c',
                                    choice_d='d', correct='a')
        return cert

    def pass_test(self, user, cert):
        Attempt.objects.create(user=user, certification=cert, passed=True, correct_count=5,
                               submitted_at=timezone.now())

    def sign_in(self, user):
        self.client.logout()
        self.client.force_login(user)
        self.client.get('/api/auth/csrf/')

    def post(self, url, data=None):
        token = self.client.cookies['csrftoken'].value
        return self.client.post(url, data if data is not None else {}, format='json', HTTP_X_CSRFTOKEN=token)

    def request_url(self, cert):
        return f'/api/vouchers/{cert.id}/request/'

    def make_voucher(self, status, user=None, cert=None):
        return VoucherRequest.objects.create(user=user or self.student, certification=cert or self.pcap,
                                             status=status)

    # --- étudiant ---

    def test_student_list(self):
        low = self.make_cert('LOW')            # progression 50 : pas de ligne
        Enrolment.objects.create(user=self.student, certification=low, progress=50)
        nopass = self.make_cert('NOPASS')      # 100 %, test non réussi
        Enrolment.objects.create(user=self.student, certification=nopass, progress=100)
        small = self.make_cert('SMALL', questions=4)  # banque trop petite
        Enrolment.objects.create(user=self.student, certification=small, progress=100)

        r = self.client.get('/api/vouchers/')
        self.assertEqual(r.status_code, 200)
        rows = {row['certification']['code']: row for row in r.data}
        self.assertEqual(set(rows), {'PCAP', 'NOPASS', 'SMALL'})
        self.assertEqual(rows['PCAP']['whiteTest'], 'passed')
        self.assertEqual(rows['NOPASS']['whiteTest'], 'not_passed')
        self.assertEqual(rows['SMALL']['whiteTest'], 'unavailable')
        self.assertEqual(rows['PCAP']['progress'], 100)
        self.assertIsNone(rows['PCAP']['voucher'])

        self.assertEqual(self.post(self.request_url(self.pcap)).status_code, 200)
        rows = {row['certification']['code']: row for row in self.client.get('/api/vouchers/').data}
        self.assertEqual(rows['PCAP']['voucher'], 'pending')

    def test_student_list_keeps_rows_with_requests(self):
        self.make_voucher(APPROVED)
        self.enrolment.progress = 50
        self.enrolment.save()
        r = self.client.get('/api/vouchers/')
        self.assertEqual([row['certification']['code'] for row in r.data], ['PCAP'])
        self.assertEqual(r.data[0]['voucher'], 'approved')

    def test_student_list_shows_earned(self):
        self.enrolment.status = 'earned'
        self.enrolment.save()
        r = self.client.get('/api/vouchers/')
        self.assertEqual(r.data[0]['voucher'], 'earned')
        self.assertFalse(VoucherRequest.objects.exists())

    def test_request_refused_when_not_eligible(self):
        self.enrolment.progress = 99
        self.enrolment.save()
        r = self.post(self.request_url(self.pcap))
        self.assertEqual((r.status_code, r.data['detail']), (403, 'Finish every video to request a voucher.'))

        other = self.make_cert('OTHER')
        Enrolment.objects.create(user=self.student, certification=other, progress=100)
        r = self.post(self.request_url(other))
        self.assertEqual((r.status_code, r.data['detail']),
                         (403, 'Pass the white test before requesting a voucher.'))

        notenrolled = self.make_cert('NONE')
        r = self.post(self.request_url(notenrolled))
        self.assertEqual((r.status_code, r.data['detail']), (403, 'Finish every video to request a voucher.'))

        r = self.post('/api/vouchers/9999/request/')
        self.assertEqual((r.status_code, r.data['detail']), (404, 'Certification not found.'))
        self.assertFalse(VoucherRequest.objects.exists())

    def test_request_again_after_reject_and_when_earned(self):
        self.make_voucher(REJECTED)
        self.assertEqual(self.post(self.request_url(self.pcap)).status_code, 200)
        self.assertEqual(VoucherRequest.objects.get().status, PENDING)
        VoucherRequest.objects.all().delete()
        self.enrolment.status = 'earned'
        self.enrolment.save()
        r = self.post(self.request_url(self.pcap))
        self.assertEqual((r.status_code, r.data), (200, {}))
        self.assertFalse(VoucherRequest.objects.exists())

    def test_repeated_request_is_unchanged_and_not_rechecked(self):
        for st in (PENDING, APPROVED):
            VoucherRequest.objects.all().delete()
            self.enrolment.progress = 100
            self.enrolment.save()
            v = self.make_voucher(st)
            self.enrolment.progress = 50
            self.enrolment.save()
            r = self.post(self.request_url(self.pcap))
            self.assertEqual((r.status_code, r.data), (200, {}))
            again = VoucherRequest.objects.get()
            self.assertEqual((again.status, again.requested_at), (st, v.requested_at))

    # --- admin ---

    def other_student(self, n):
        return self.make_user(f's{n}@tek-up.de', STUDENT)

    def seed_states(self):
        """Une demande dans chaque état, la plus ancienne en premier. Renvoie {état: voucher}."""
        out = {}
        for n, st in enumerate([PENDING, APPROVED, REJECTED, EARNED]):
            user = self.other_student(n)
            Enrolment.objects.create(user=user, certification=self.pcap, progress=100,
                                     status='earned' if st == EARNED else 'in_progress')
            out[st] = self.make_voucher(APPROVED if st == EARNED else st, user=user)
        return out

    def test_admin_list_filters_and_counts(self):
        vouchers = self.seed_states()
        self.sign_in(self.admin)
        r = self.client.get('/api/vouchers/admin/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['counts'], {'all': 4, 'pending': 1, 'approved': 1, 'rejected': 1, 'earned': 1})
        # Le plus récent d'abord : earned a été créé en dernier.
        self.assertEqual([row['status'] for row in r.data['rows']], [EARNED, REJECTED, APPROVED, PENDING])
        row = r.data['rows'][-1]
        self.assertEqual(row['id'], vouchers[PENDING].id)
        self.assertEqual(row['student'], {'email': 's0@tek-up.de', 'firstname': 'Sarra', 'lastname': 'Ben Ali'})
        self.assertEqual(row['certification'], {'code': 'PCAP', 'name': 'PCAP', 'provider': 'Test'})
        self.assertIn('requestedAt', row)
        for st in (PENDING, APPROVED, REJECTED, EARNED):
            r = self.client.get(f'/api/vouchers/admin/?filter={st}')
            self.assertEqual([x['status'] for x in r.data['rows']], [st])
            self.assertEqual(r.data['counts']['all'], 4)
        r = self.client.get('/api/vouchers/admin/?filter=bogus')
        self.assertEqual(len(r.data['rows']), 4)

    def test_approve_needs_password(self):
        v = self.make_voucher(PENDING)
        self.sign_in(self.admin)
        r = self.post(f'/api/vouchers/admin/{v.id}/', {'action': 'approve', 'password': PASSWORD})
        self.assertEqual((r.status_code, r.data), (200, {}))
        v.refresh_from_db()
        self.assertEqual(v.status, APPROVED)

    def test_approve_wrong_password(self):
        v = self.make_voucher(PENDING)
        self.sign_in(self.admin)
        for body in ({'action': 'approve', 'password': 'nope'}, {'action': 'approve', 'password': ''},
                     {'action': 'approve'}):
            r = self.post(f'/api/vouchers/admin/{v.id}/', body)
            self.assertEqual(r.status_code, 400)
            self.assertEqual(r.data['detail'], 'Incorrect admin password — the voucher was not approved.')
            v.refresh_from_db()
            self.assertEqual(v.status, PENDING)

    def test_admin_action_not_allowed(self):
        v = self.make_voucher(PENDING)
        self.sign_in(self.admin)
        url = f'/api/vouchers/admin/{v.id}/'
        for body in ({'action': 'reset'}, {'action': 'earn'}, {'action': 'explode'}, {},
                     {'action': []}, {'action': {}}, {'action': 5}):
            r = self.post(url, body)
            self.assertEqual((r.status_code, r.data['detail']), (400, NOT_ALLOWED))
        # Corps qui n'est pas un objet JSON : 400, pas 500.
        token = self.client.cookies['csrftoken'].value
        r = self.client.post(url, [1, 2], format='json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual((r.status_code, r.data['detail']), (400, NOT_ALLOWED))
        v.refresh_from_db()
        self.assertEqual(v.status, PENDING)

    def test_admin_unknown_id(self):
        self.sign_in(self.admin)
        r = self.post('/api/vouchers/admin/9999/', {'action': 'reject'})
        self.assertEqual((r.status_code, r.data['detail']), (404, 'Voucher request not found.'))

    def test_reject_and_reset(self):
        v = self.make_voucher(PENDING)
        self.sign_in(self.admin)
        url = f'/api/vouchers/admin/{v.id}/'
        self.assertEqual(self.post(url, {'action': 'reject'}).status_code, 200)
        self.assertEqual(self.post(url, {'action': 'reset'}).status_code, 200)
        v.refresh_from_db()
        self.assertEqual(v.status, PENDING)

    def test_earn_marks_enrolment(self):
        v = self.make_voucher(APPROVED)
        self.sign_in(self.admin)
        r = self.post(f'/api/vouchers/admin/{v.id}/', {'action': 'earn'})
        self.assertEqual((r.status_code, r.data), (200, {}))
        self.sign_in(self.student)
        mine = self.client.get('/api/certifications/mine/').data['items']
        self.assertEqual(mine[0]['status'], 'earned')
        self.assertIsNotNone(mine[0]['earnedAt'])

    def test_permissions(self):
        v = self.make_voucher(PENDING)
        admin_urls = ['/api/vouchers/admin/', f'/api/vouchers/admin/{v.id}/']
        student_urls = ['/api/vouchers/', self.request_url(self.pcap)]

        def hit(url):
            return (self.post(url, {'action': 'reject'}) if url != admin_urls[0] and url != student_urls[0]
                    else self.client.get(url)).status_code

        # étudiant sur l'admin
        for url in admin_urls:
            self.assertEqual(hit(url), 403, url)
        # admin sur l'étudiant
        self.sign_in(self.admin)
        for url in student_urls:
            self.assertEqual(hit(url), 403, url)
        # anonyme
        self.client.logout()
        self.client.get('/api/auth/csrf/')
        for url in admin_urls + student_urls:
            self.assertEqual(hit(url), 403, url)
        v.refresh_from_db()
        self.assertEqual(v.status, PENDING)
