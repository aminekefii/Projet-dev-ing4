from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from courses.models import Certification, Enrolment
from courses.views import IsStudent, cert_json, error

from . import services
from .models import QUESTION_COUNT, Attempt

CHOICES = ('A', 'B', 'C', 'D')


def choices_of(item):
    return {'A': item.choice_a, 'B': item.choice_b, 'C': item.choice_c, 'D': item.choice_d}


class WhiteTestView(APIView):
    """Base des cinq pages : certification connue (404), puis test débloqué (403)."""

    permission_classes = [IsStudent]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.cert = Certification.objects.filter(pk=kwargs['cert_id']).first()

    def check(self, request):
        """Renvoie une réponse d'erreur, ou None si l'étudiant peut passer le test."""
        if self.cert is None:
            return error('Certification not found.', status.HTTP_404_NOT_FOUND)
        unlocked = Enrolment.objects.filter(user=request.user, certification=self.cert, progress__gte=100).exists()
        if not unlocked:
            return error('Finish every video to unlock the white test.', status.HTTP_403_FORBIDDEN)
        return None


class IntroView(WhiteTestView):
    """GET /api/white-test/<id>/"""

    def get(self, request, cert_id):
        denied = self.check(request)
        if denied:
            return denied
        attempt = services.latest_attempt(request.user, self.cert)
        in_progress = None
        if attempt and attempt.submitted_at is None:
            in_progress = {'remainingSeconds': services.remaining_seconds(attempt)}
        return Response({
            'certification': cert_json(self.cert),
            'questionCount': QUESTION_COUNT,
            'available': services.is_available(self.cert),
            'inProgress': in_progress,
        })


class StartView(WhiteTestView):
    """POST /api/white-test/<id>/start/ : tire 5 questions et lance le chrono."""

    def post(self, request, cert_id):
        denied = self.check(request)
        if denied:
            return denied
        if not services.is_available(self.cert):
            return error('No white test available yet.')
        try:
            with transaction.atomic():
                services.draw_attempt(request.user, self.cert)
        except IntegrityError:
            # Seule la course « un autre démarrage a déjà ouvert la tentative » est avalée.
            if not Attempt.objects.filter(user=request.user, certification=self.cert, submitted_at__isnull=True).exists():
                raise
        return Response({})


class CurrentView(WhiteTestView):
    """GET /api/white-test/<id>/current/ : la question à répondre maintenant."""

    def get(self, request, cert_id):
        denied = self.check(request)
        if denied:
            return denied
        attempt = services.latest_attempt(request.user, self.cert)
        if attempt is None:
            return Response({'status': 'none'})
        if attempt.submitted_at is not None:
            return Response({'status': 'submitted'})
        item = attempt.items.get(position=attempt.current_index)
        return Response({
            'status': 'question', 'index': attempt.current_index, 'total': QUESTION_COUNT,
            'question': item.text, 'choices': choices_of(item), 'selected': item.answer or None,
            'remainingSeconds': services.remaining_seconds(attempt),
        })


class AnswerView(WhiteTestView):
    """POST /api/white-test/<id>/answer/ avec {choice, index} : enregistre la réponse et passe à la suivante."""

    def post(self, request, cert_id):
        denied = self.check(request)
        if denied:
            return denied
        # Un corps JSON qui n'est pas un objet (liste, texte) équivaut à aucun choix.
        body = request.data if isinstance(request.data, dict) else {}
        choice, index = body.get('choice'), body.get('index')
        # Le verrou empêche un double clic d'enregistrer deux réponses ou de sauter une question.
        with transaction.atomic():
            attempt = (Attempt.objects.select_for_update()
                       .filter(user=request.user, certification=self.cert).order_by('-started_at', '-id').first())
            if attempt is None:
                return error('No white test in progress.', status.HTTP_404_NOT_FOUND)
            services.close_if_expired(attempt)
            if attempt.submitted_at is not None:
                return Response({'status': 'submitted'})
            if choice not in CHOICES or not isinstance(index, int) or isinstance(index, bool):
                return error('Please select an answer to continue.')
            # Doublon (autre onglet, nouvel essai) : la question vue n'est plus la courante, on ne stocke rien.
            if index != attempt.current_index:
                return Response({'status': 'next'})
            item = attempt.items.get(position=attempt.current_index)
            item.answer = choice
            item.save()
            attempt.current_index += 1
            if attempt.current_index >= QUESTION_COUNT:
                services.finish(attempt, timezone.now())
                return Response({'status': 'submitted'})
            attempt.save()
        return Response({'status': 'next'})


class ResultView(WhiteTestView):
    """GET /api/white-test/<id>/result/ : la dernière tentative, si elle est terminée."""

    def get(self, request, cert_id):
        denied = self.check(request)
        if denied:
            return denied
        attempt = services.latest_attempt(request.user, self.cert)
        if attempt is None or attempt.submitted_at is None:
            return error('No white test result yet.', status.HTTP_404_NOT_FOUND)
        items = [{
            'question': i.text, 'choices': choices_of(i), 'userAnswer': i.answer or None,
            'correctAnswer': i.correct, 'isCorrect': i.answer == i.correct,
        } for i in attempt.items.all()]
        return Response({
            'certification': cert_json(self.cert), 'correct': attempt.correct_count, 'total': QUESTION_COUNT,
            'pct': round(100 * attempt.correct_count / QUESTION_COUNT), 'passed': attempt.passed, 'items': items,
        })
