from django.conf import settings
from django.db import models
from django.db.models import Q

from courses.models import Certification

QUESTION_COUNT = 5
TIME_LIMIT_SECONDS = 600
PASS_PCT = 70

LETTERS = [('A', 'A'), ('B', 'B'), ('C', 'C'), ('D', 'D')]


class Question(models.Model):
    certification = models.ForeignKey(Certification, on_delete=models.CASCADE, related_name='questions')
    text = models.TextField()
    choice_a = models.CharField(max_length=300)
    choice_b = models.CharField(max_length=300)
    choice_c = models.CharField(max_length=300)
    choice_d = models.CharField(max_length=300)
    correct = models.CharField(max_length=1, choices=LETTERS)
    # Une question inactive n'est jamais tirée.
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.certification.code}: {self.text[:50]}'


class Attempt(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='white_test_attempts')
    certification = models.ForeignKey(Certification, on_delete=models.CASCADE, related_name='white_test_attempts')
    started_at = models.DateTimeField(auto_now_add=True)
    current_index = models.PositiveSmallIntegerField(default=0)
    # Vides tant que la tentative est ouverte.
    submitted_at = models.DateTimeField(null=True, blank=True)
    correct_count = models.PositiveSmallIntegerField(null=True, blank=True)
    passed = models.BooleanField(null=True, blank=True)

    class Meta:
        constraints = [
            # Au plus une tentative ouverte par étudiant et certification.
            models.UniqueConstraint(
                fields=['user', 'certification'], condition=Q(submitted_at__isnull=True), name='one_open_attempt',
            ),
        ]

    def __str__(self):
        return f'{self.user} / {self.certification.code} / {self.started_at:%Y-%m-%d %H:%M}'


class AttemptItem(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name='items')
    position = models.PositiveSmallIntegerField()
    # Gardée pour les stats ; vidée si la question est supprimée.
    question = models.ForeignKey(Question, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    # Copies figées : les résultats passés ne lisent jamais la question vivante.
    text = models.TextField()
    choice_a = models.CharField(max_length=300)
    choice_b = models.CharField(max_length=300)
    choice_c = models.CharField(max_length=300)
    choice_d = models.CharField(max_length=300)
    correct = models.CharField(max_length=1, choices=LETTERS)
    answer = models.CharField(max_length=1, blank=True)  # vide = pas répondu

    class Meta:
        ordering = ['position']
        constraints = [models.UniqueConstraint(fields=['attempt', 'position'], name='unique_item_position')]
