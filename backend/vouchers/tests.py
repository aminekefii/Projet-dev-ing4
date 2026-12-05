from django.contrib.auth.models import Group
from django.test import TestCase
from django.utils import timezone

from accounts.models import STUDENT, User
from courses.models import Certification, Enrolment

from .models import APPROVED, EARNED, PENDING, REJECTED, VoucherRequest
from .services import ActionNotAllowed, apply_action, request_voucher, state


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
