import itertools
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth.models import Group
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from accounts.models import ADMIN, STUDENT, User
from courses.models import Certification, Enrolment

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

    def test_close_all_expired_closes_only_expired(self):
        add_questions(self.cert, 5)
        old = services.draw_attempt(self.user, self.cert)
        answer(old, 5)
        backdate(old, 601)
        fresh = services.draw_attempt(make_student('b@example.com'), self.cert)
        self.assertEqual(services.close_all_expired(), 1)
        old.refresh_from_db()
        fresh.refresh_from_db()
        self.assertIs(old.passed, True)
        self.assertEqual(old.submitted_at, old.started_at + timedelta(seconds=600))
        self.assertIsNone(fresh.submitted_at)

    def test_close_all_expired_twice_is_harmless(self):
        add_questions(self.cert, 5)
        attempt = services.draw_attempt(self.user, self.cert)
        backdate(attempt, 601)
        self.assertEqual(services.close_all_expired(), 1)
        self.assertEqual(services.close_all_expired(), 0)
        attempt.refresh_from_db()
        self.assertEqual(attempt.correct_count, 0)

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

    def test_remaining_seconds_rounds_up(self):
        add_questions(self.cert, 5)
        attempt = services.draw_attempt(self.user, self.cert)
        backdate(attempt, 100.5)
        now = attempt.started_at + timedelta(seconds=100.5)
        self.assertEqual(services.remaining_seconds(attempt, now), 500)
        self.assertEqual(services.remaining_seconds(attempt, attempt.started_at + timedelta(seconds=9999)), 0)

    def test_finish_only_writes_its_own_fields(self):
        add_questions(self.cert, 5)
        attempt = services.draw_attempt(self.user, self.cert)
        stale = Attempt.objects.get(pk=attempt.pk)
        Attempt.objects.filter(pk=attempt.pk).update(current_index=3)
        services.finish(stale, timezone.now())
        got = Attempt.objects.get(pk=attempt.pk)
        self.assertEqual(got.current_index, 3)  # un save() complet l'aurait remis à 0
        self.assertIsNotNone(got.submitted_at)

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


PASSWORD = 'blue-falcon-42'
LOCKED = 'Finish every video to unlock the white test.'


class WhiteTestApiTests(APITestCase):
    def setUp(self):
        # Comme le navigateur : le CSRF est vérifié, il faut d'abord récupérer le cookie.
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.get('/api/auth/csrf/')
        self.user = make_student()
        self.cert = make_cert()
        Enrolment.objects.create(user=self.user, certification=self.cert, progress=100)
        add_questions(self.cert, 6)
        self.sign_in(self.user)

    # --- helpers ---

    def sign_in(self, user):
        self.client.logout()
        self.client.force_login(user)
        self.client.get('/api/auth/csrf/')

    def url(self, name='', cert=None):
        return f'/api/white-test/{(cert or self.cert).id}/{name}'

    def post(self, name, data=None, cert=None):
        token = self.client.cookies['csrftoken'].value
        return self.client.post(self.url(name, cert), data if data is not None else {}, format='json', HTTP_X_CSRFTOKEN=token)

    def start(self):
        r = self.post('start/')
        self.assertEqual(r.status_code, 200)
        return Attempt.objects.get(user=self.user, certification=self.cert, submitted_at__isnull=True)

    def answer_correct(self, attempt):
        """Répond juste à la question affichée ; renvoie la réponse du serveur."""
        index = self.client.get(self.url('current/')).data['index']
        letter = attempt.items.get(position=index).correct
        return self.post('answer/', {'choice': letter, 'index': index})

    # --- intro and access ---

    def test_intro(self):
        r = self.client.get(self.url())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['certification']['code'], 'PCAP')
        self.assertEqual(r.data['questionCount'], 5)
        self.assertIs(r.data['available'], True)
        self.assertIsNone(r.data['inProgress'])
        self.start()
        r = self.client.get(self.url())
        self.assertIn(r.data['inProgress']['remainingSeconds'], (599, 600))

    def test_intro_unavailable_and_start_refused(self):
        Question.objects.filter(pk=Question.objects.first().pk).delete()
        Question.objects.filter(pk=Question.objects.first().pk).delete()
        self.assertEqual(Question.objects.count(), 4)
        self.assertIs(self.client.get(self.url()).data['available'], False)
        r = self.post('start/')
        self.assertEqual((r.status_code, r.data['detail']), (400, 'No white test available yet.'))
        self.assertEqual(Attempt.objects.count(), 0)

    def calls(self, cert=None):
        return [
            self.client.get(self.url('', cert)), self.post('start/', cert=cert), self.client.get(self.url('current/', cert)),
            self.post('answer/', {'choice': 'A', 'index': 0}, cert=cert), self.client.get(self.url('result/', cert)),
        ]

    def test_every_endpoint_checks_unlock(self):
        Enrolment.objects.filter(user=self.user).update(progress=99)
        for r in self.calls():
            self.assertEqual((r.status_code, r.data['detail']), (403, LOCKED))
        Enrolment.objects.all().delete()
        for r in self.calls():
            self.assertEqual((r.status_code, r.data['detail']), (403, LOCKED))
        unknown = Certification(id=9999)
        for r in self.calls(unknown):
            self.assertEqual((r.status_code, r.data['detail']), (404, 'Certification not found.'))
        self.assertEqual(Attempt.objects.count(), 0)

    def test_only_students(self):
        admin = User.objects.create_user(email='admin@tek-up.de', password=PASSWORD, first_name='A', last_name='B')
        admin.groups.add(Group.objects.get(name=ADMIN))
        self.sign_in(admin)
        self.assertEqual(self.client.get(self.url()).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.url()).status_code, 403)

    # --- taking the test ---

    def test_full_run_pass(self):
        attempt = self.start()
        for i in range(5):
            r = self.answer_correct(attempt)
            self.assertEqual(r.data, {'status': 'next' if i < 4 else 'submitted'})
        self.assertEqual(self.client.get(self.url('current/')).data, {'status': 'submitted'})
        r = self.client.get(self.url('result/'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.data['correct'], r.data['total'], r.data['pct'], r.data['passed']), (5, 5, 100, True))
        self.assertEqual(r.data['certification']['code'], 'PCAP')
        self.assertEqual([i['question'] for i in r.data['items']], [i.text for i in attempt.items.all()])
        first = r.data['items'][0]
        self.assertEqual(first['choices'], {'A': 'a', 'B': 'b', 'C': 'c', 'D': 'd'})
        self.assertEqual((first['userAnswer'], first['correctAnswer'], first['isCorrect']), ('B', 'B', True))
        self.assertTrue(services.has_passed(self.user, self.cert))

    def test_current_shape(self):
        self.assertEqual(self.client.get(self.url('current/')).data, {'status': 'none'})
        attempt = self.start()
        r = self.client.get(self.url('current/'))
        item = attempt.items.get(position=0)
        self.assertEqual({k: r.data[k] for k in ('status', 'index', 'total', 'question', 'choices', 'selected')}, {
            'status': 'question', 'index': 0, 'total': 5, 'question': item.text,
            'choices': {'A': 'a', 'B': 'b', 'C': 'c', 'D': 'd'}, 'selected': None,
        })
        self.assertIn(r.data['remainingSeconds'], (599, 600))

    def test_answer_rejects_bad_choice(self):
        attempt = self.start()
        for bad in (None, 'E', 'a'):
            r = self.post('answer/', {'choice': bad, 'index': 0})
            self.assertEqual((r.status_code, r.data['detail']), (400, 'Please select an answer to continue.'))
        self.assertEqual(self.post('answer/', {}).status_code, 400)
        attempt.refresh_from_db()
        self.assertEqual(attempt.current_index, 0)
        self.assertEqual(attempt.items.exclude(answer='').count(), 0)

    def test_current_resumes_same_question(self):
        attempt = self.start()
        self.post('answer/', {'choice': 'A', 'index': 0})
        self.post('answer/', {'choice': 'C', 'index': 1})
        r = self.client.get(self.url('current/'))
        self.assertEqual((r.data['index'], r.data['selected']), (2, None))
        self.assertEqual(list(attempt.items.values_list('answer', flat=True)), ['A', 'C', '', '', ''])

    def test_timeout_on_current_and_answer(self):
        attempt = self.start()
        backdate(attempt, 601)
        self.assertEqual(self.client.get(self.url('current/')).data, {'status': 'submitted'})
        attempt = self.start()
        backdate(attempt, 601)
        self.assertEqual(self.post('answer/', {'choice': 'A', 'index': 0}).data, {'status': 'submitted'})
        self.assertEqual(attempt.items.exclude(answer='').count(), 0)
        self.assertIsNotNone(Attempt.objects.get(pk=attempt.pk).submitted_at)

    def test_answer_after_submit_returns_submitted(self):
        attempt = self.start()
        for _ in range(5):
            self.answer_correct(attempt)
        before = list(attempt.items.values_list('answer', flat=True))
        self.assertEqual(self.post('answer/', {'choice': 'A', 'index': 0}).data, {'status': 'submitted'})
        self.assertEqual(list(attempt.items.values_list('answer', flat=True)), before)

    def test_answer_stale_index_is_not_stored(self):
        attempt = self.start()
        self.assertEqual(self.post('answer/', {'choice': 'A', 'index': 0}).data, {'status': 'next'})
        # Doublon (autre onglet, nouvel essai) : l'index vu est périmé, la question 2 reste intacte.
        self.assertEqual(self.post('answer/', {'choice': 'C', 'index': 0}).data, {'status': 'next'})
        attempt.refresh_from_db()
        self.assertEqual(attempt.current_index, 1)
        self.assertEqual(list(attempt.items.values_list('answer', flat=True)), ['A', '', '', '', ''])

    def test_answer_requires_int_index(self):
        attempt = self.start()
        for body in ({'choice': 'A'}, {'choice': 'A', 'index': 'x'}, {'choice': 'A', 'index': None}, {'choice': 'A', 'index': True}):
            r = self.post('answer/', body)
            self.assertEqual((r.status_code, r.data['detail']), (400, 'Please select an answer to continue.'))
        attempt.refresh_from_db()
        self.assertEqual(attempt.current_index, 0)

    def test_current_not_zero_remaining_before_deadline(self):
        attempt = self.start()
        backdate(attempt, 599.4)
        self.assertEqual(self.client.get(self.url('current/')).data['remainingSeconds'], 1)

    def test_answer_non_object_body(self):
        attempt = self.start()
        token = self.client.cookies['csrftoken'].value
        for body in ([], 'A'):
            r = self.client.post(self.url('answer/'), body, format='json', HTTP_X_CSRFTOKEN=token)
            self.assertEqual((r.status_code, r.data['detail']), (400, 'Please select an answer to continue.'))
        self.assertEqual(attempt.items.exclude(answer='').count(), 0)

    def test_answer_without_attempt(self):
        r = self.post('answer/', {'choice': 'A', 'index': 0})
        self.assertEqual((r.status_code, r.data['detail']), (404, 'No white test in progress.'))

    # --- starting again ---

    def test_start_keeps_expired_attempt_as_finished(self):
        attempt = self.start()
        for _ in range(4):
            self.answer_correct(attempt)
        backdate(attempt, 601)
        self.start()
        self.assertEqual(Attempt.objects.count(), 2)
        old = Attempt.objects.get(pk=attempt.pk)
        self.assertIsNotNone(old.submitted_at)
        self.assertIs(old.passed, True)
        self.assertTrue(services.has_passed(self.user, self.cert))

    def test_start_discards_attempt_in_time(self):
        self.start()
        self.post('answer/', {'choice': 'A', 'index': 0})
        self.start()
        self.assertEqual(Attempt.objects.count(), 1)
        self.assertEqual(self.client.get(self.url('current/')).data['index'], 0)

    def test_start_when_other_request_already_started(self):
        # Deux démarrages simultanés : celui qui perd la course reçoit aussi 200.
        self.start()
        with mock.patch('whitetest.views.services.draw_attempt', side_effect=IntegrityError):
            r = self.post('start/')
        self.assertEqual((r.status_code, r.data), (200, {}))
        self.assertEqual(Attempt.objects.count(), 1)

    # --- result ---

    def test_result_404_while_open_or_none(self):
        self.assertEqual(self.client.get(self.url('result/')).status_code, 404)
        attempt = self.start()
        self.assertEqual(self.client.get(self.url('result/')).status_code, 404)
        backdate(attempt, 601)
        r = self.client.get(self.url('result/'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.data['correct'], r.data['passed']), (0, False))
        self.assertIsNone(r.data['items'][0]['userAnswer'])

    def test_result_uses_copied_question_text(self):
        attempt = self.start()
        for _ in range(5):
            self.answer_correct(attempt)
        items = list(attempt.items.all())
        old_texts = [i.text for i in items]
        Question.objects.filter(pk=items[0].question_id).update(text='Changed')
        gone = items[1].question_id
        Question.objects.filter(pk=gone).delete()
        r = self.client.get(self.url('result/'))
        self.assertEqual([i['question'] for i in r.data['items']], old_texts)
        deleted_item = AttemptItem.objects.get(pk=items[1].pk)
        self.assertIsNone(deleted_item.question_id)
        self.assertEqual(deleted_item.text, old_texts[1])

    def test_result_shows_latest_attempt(self):
        first = services.draw_attempt(self.user, self.cert)
        answer(first, 0)
        services.finish(first, timezone.now())
        r = self.client.get(self.url('result/'))
        self.assertIs(r.data['passed'], False)
        second = services.draw_attempt(self.user, self.cert)
        answer(second, 5)
        services.finish(second, timezone.now())
        r = self.client.get(self.url('result/'))
        self.assertIs(r.data['passed'], True)


class SeedQuestionsTests(TestCase):
    def test_seed_adds_twenty_pcap_questions_once(self):
        cert = make_cert('PCAP')
        call_command('seed_questions', stdout=StringIO())
        call_command('seed_questions', stdout=StringIO())
        questions = Question.objects.filter(certification=cert)
        self.assertEqual(questions.count(), 20)
        for q in questions:
            self.assertTrue(q.active)
            self.assertIn(q.correct, 'ABCD')
            for choice in (q.choice_a, q.choice_b, q.choice_c, q.choice_d):
                self.assertTrue(choice.strip())

    def test_seed_adds_twenty_pcep_questions_once(self):
        pcep, pcap = make_cert('PCEP'), make_cert('PCAP')
        call_command('seed_questions', stdout=StringIO())
        call_command('seed_questions', stdout=StringIO())
        questions = Question.objects.filter(certification=pcep)
        self.assertEqual(questions.count(), 20)
        self.assertEqual(len(set(questions.values_list('text', flat=True))), 20)
        for q in questions:
            self.assertTrue(q.active)
            self.assertIn(q.correct, 'ABCD')
            choices = [q.choice_a, q.choice_b, q.choice_c, q.choice_d]
            self.assertTrue(all(c.strip() for c in choices))
            self.assertEqual(len(set(choices)), 4, q.text)
        self.assertEqual(Question.objects.filter(certification=pcap).count(), 20)

    def test_seed_without_certifications_does_nothing(self):
        out = StringIO()
        call_command('seed_questions', stdout=out)
        self.assertEqual(Question.objects.count(), 0)
        self.assertIn('PCAP', out.getvalue())
        self.assertIn('PCEP', out.getvalue())
