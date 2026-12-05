import itertools
from datetime import timedelta

from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from accounts.models import STUDENT, User
from courses.models import Certification

from . import services
from .models import Attempt, AttemptItem, Question

_counter = itertools.count()


def make_student(email='sarra@example.com'):
    user = User.objects.create_user(email=email, password='blue-falcon-42', first_name='Sarra', last_name='Test')
    user.groups.add(Group.objects.get(name=STUDENT))
    return user


def make_cert(code='PCAP'):
    return Certification.objects.create(code=code, name=code, provider='Test', category='technical')


def add_questions(cert, n, active=True):
    return [
        Question.objects.create(
            certification=cert, text=f'Question {next(_counter)}', choice_a='a', choice_b='b',
            choice_c='c', choice_d='d', correct='B', active=active,
        )
        for _ in range(n)
    ]


def backdate(attempt, seconds):
    Attempt.objects.filter(pk=attempt.pk).update(started_at=timezone.now() - timedelta(seconds=seconds))
    attempt.refresh_from_db()


def answer(attempt, n_correct):
    for item in attempt.items.all():
        item.answer = item.correct if item.position < n_correct else 'A'
        item.save()


class ServicesTests(TestCase):
    def setUp(self):
        self.user = make_student()
        self.cert = make_cert()

    def test_is_available_needs_five_active(self):
        add_questions(self.cert, 4)
        add_questions(self.cert, 3, active=False)
        self.assertFalse(services.is_available(self.cert))
        add_questions(self.cert, 1)
        self.assertTrue(services.is_available(self.cert))

    def test_draw_picks_five_distinct_active_questions_and_copies_them(self):
        add_questions(self.cert, 6)
        inactive = add_questions(self.cert, 2, active=False)
        attempt = services.draw_attempt(self.user, self.cert)
        items = list(attempt.items.all())
        self.assertEqual([i.position for i in items], [0, 1, 2, 3, 4])
        self.assertEqual(len({i.question_id for i in items}), 5)
        self.assertFalse({i.question_id for i in items} & {q.id for q in inactive})
        for item in items:
            self.assertEqual(item.text, item.question.text)
            self.assertEqual(item.correct, item.question.correct)
            self.assertEqual(item.answer, '')

    def test_draw_deletes_open_attempt_in_time(self):
        add_questions(self.cert, 5)
        services.draw_attempt(self.user, self.cert)
        services.draw_attempt(self.user, self.cert)
        self.assertEqual(Attempt.objects.count(), 1)

    def test_close_if_expired_scores_unanswered_as_wrong(self):
        add_questions(self.cert, 5)
        attempt = services.draw_attempt(self.user, self.cert)
        answer(attempt, 4)
        backdate(attempt, 601)
        attempt = services.close_if_expired(attempt)
        self.assertEqual(attempt.correct_count, 4)
        self.assertIs(attempt.passed, True)
        self.assertEqual(attempt.submitted_at, attempt.started_at + timedelta(seconds=600))

        other = make_student('b@example.com')
        attempt = services.draw_attempt(other, self.cert)
        answer(attempt, 3)
        backdate(attempt, 601)
        attempt = services.close_if_expired(attempt)
        self.assertEqual(attempt.correct_count, 3)
        self.assertIs(attempt.passed, False)

    def test_remaining_seconds_floors(self):
        add_questions(self.cert, 5)
        attempt = services.draw_attempt(self.user, self.cert)
        backdate(attempt, 100.5)
        now = attempt.started_at + timedelta(seconds=100.5)
        self.assertEqual(services.remaining_seconds(attempt, now), 499)
        self.assertEqual(services.remaining_seconds(attempt, attempt.started_at + timedelta(seconds=9999)), 0)

    def test_has_passed_closes_expired_attempt(self):
        add_questions(self.cert, 5)
        attempt = services.draw_attempt(self.user, self.cert)
        answer(attempt, 4)
        backdate(attempt, 601)
        self.assertIsNone(Attempt.objects.get(pk=attempt.pk).submitted_at)
        self.assertTrue(services.has_passed(self.user, self.cert))
        self.assertIsNotNone(Attempt.objects.get(pk=attempt.pk).submitted_at)

    def test_pass_is_permanent(self):
        add_questions(self.cert, 5)
        first = services.draw_attempt(self.user, self.cert)
        answer(first, 5)
        services.finish(first, timezone.now())
        second = services.draw_attempt(self.user, self.cert)
        answer(second, 0)
        services.finish(second, timezone.now())
        self.assertIs(Attempt.objects.get(pk=second.pk).passed, False)
        self.assertTrue(services.has_passed(self.user, self.cert))
        self.assertEqual(services.latest_attempt(self.user, self.cert).pk, second.pk)

    def test_one_open_attempt_constraint(self):
        Attempt.objects.create(user=self.user, certification=self.cert)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Attempt.objects.create(user=self.user, certification=self.cert)
