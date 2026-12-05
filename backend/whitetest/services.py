import math
import random
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import PASS_PCT, QUESTION_COUNT, TIME_LIMIT_SECONDS, Attempt, AttemptItem, Question


def deadline(attempt):
    return attempt.started_at + timedelta(seconds=TIME_LIMIT_SECONDS)


def remaining_seconds(attempt, now=None):
    now = now or timezone.now()
    return max(0, math.ceil((deadline(attempt) - now).total_seconds()))


def finish(attempt, submitted_at):
    # Les questions sans réponse comptent comme fausses.
    correct = sum(1 for item in attempt.items.all() if item.answer == item.correct)
    attempt.correct_count = correct
    attempt.passed = round(100 * correct / QUESTION_COUNT) >= PASS_PCT
    attempt.submitted_at = submitted_at
    attempt.save(update_fields=['submitted_at', 'correct_count', 'passed'])
    return attempt


def close_if_expired(attempt, now=None):
    now = now or timezone.now()
    if attempt.submitted_at is None and now >= deadline(attempt):
        finish(attempt, deadline(attempt))
    return attempt


def close_expired(user, certification):
    # Verrou + relecture : une réponse concurrente a pu clore la tentative entre-temps.
    with transaction.atomic():
        attempt = (Attempt.objects.select_for_update()
                   .filter(user=user, certification=certification, submitted_at__isnull=True).first())
        if attempt and attempt.submitted_at is None:
            close_if_expired(attempt)


def close_all_expired(now=None):
    """Clôt toutes les tentatives ouvertes dont le temps est écoulé (pour les stats admin). Renvoie leur nombre."""
    now = now or timezone.now()
    closed = 0
    with transaction.atomic():
        expired = (Attempt.objects.select_for_update()
                   .filter(submitted_at__isnull=True, started_at__lte=now - timedelta(seconds=TIME_LIMIT_SECONDS))
                   .prefetch_related('items'))
        for attempt in expired:
            if attempt.submitted_at is None:
                finish(attempt, deadline(attempt))
                closed += 1
    return closed


def latest_attempt(user, certification):
    close_expired(user, certification)
    return Attempt.objects.filter(user=user, certification=certification).order_by('-started_at', '-id').first()


def is_available(certification):
    return Question.objects.filter(certification=certification, active=True).count() >= QUESTION_COUNT


def draw_attempt(user, certification):
    with transaction.atomic():
        close_expired(user, certification)
        Attempt.objects.filter(user=user, certification=certification, submitted_at__isnull=True).delete()
        questions = random.sample(list(Question.objects.filter(certification=certification, active=True)), QUESTION_COUNT)
        attempt = Attempt.objects.create(user=user, certification=certification)
        AttemptItem.objects.bulk_create([
            AttemptItem(
                attempt=attempt, position=i, question=q, text=q.text, choice_a=q.choice_a, choice_b=q.choice_b,
                choice_c=q.choice_c, choice_d=q.choice_d, correct=q.correct,
            )
            for i, q in enumerate(questions)
        ])
    return attempt


def has_passed(user, certification):
    close_expired(user, certification)
    return Attempt.objects.filter(user=user, certification=certification, passed=True).exists()
