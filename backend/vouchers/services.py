from django.db import transaction
from django.utils import timezone

from courses.models import Enrolment

from .models import APPROVED, EARNED, PENDING, REJECTED, VoucherRequest


class ActionNotAllowed(Exception):
    pass


class VoucherGone(Exception):
    """La demande n'existe plus au moment de l'action."""


# Action -> (états de départ autorisés)
ALLOWED_FROM = {
    'approve': {PENDING},
    'reject': {PENDING},
    'reset': {APPROVED, REJECTED},
    'earn': {APPROVED},
}


def enrolment_for(user, certification):
    return Enrolment.objects.filter(user=user, certification=certification).first()


def state(voucher):
    """État dérivé : 'earned' si l'inscription est obtenue, sinon le statut du bon."""
    enrolment = enrolment_for(voucher.user_id, voucher.certification_id)
    if enrolment is not None and enrolment.status == 'earned':
        return EARNED
    return voucher.status


def request_voucher(user, certification):
    """Crée ou relance une demande. L'éligibilité est vérifiée par l'appelant."""
    with transaction.atomic():
        voucher, created = VoucherRequest.objects.select_for_update().get_or_create(
            user=user, certification=certification)
        if not created and voucher.status == REJECTED:
            voucher.status = PENDING
            voucher.requested_at = timezone.now()
            voucher.decided_at = None
            voucher.save(update_fields=['status', 'requested_at', 'decided_at'])
        return voucher


def apply_action(voucher, action):
    if action not in ALLOWED_FROM:
        raise ActionNotAllowed(action)
    with transaction.atomic():
        # Relecture sous verrou : l'état peut avoir changé depuis le chargement.
        try:
            locked = VoucherRequest.objects.select_for_update().get(pk=voucher.pk)
        except VoucherRequest.DoesNotExist:
            raise VoucherGone(voucher.pk)  # supprimée entre-temps (ex. annulation)
        if state(locked) not in ALLOWED_FROM[action]:
            raise ActionNotAllowed(action)
        now = timezone.now()
        if action == 'earn':
            enrolment = enrolment_for(locked.user_id, locked.certification_id)
            if enrolment is None:
                raise ActionNotAllowed(action)
            enrolment.status = 'earned'
            enrolment.earned_at = now
            enrolment.save(update_fields=['status', 'earned_at'])
        else:
            if action == 'approve':
                locked.status, locked.decided_at = APPROVED, now
            elif action == 'reject':
                locked.status, locked.decided_at = REJECTED, now
            else:
                locked.status, locked.decided_at = PENDING, None
            locked.save(update_fields=['status', 'decided_at'])
            voucher.status, voucher.decided_at = locked.status, locked.decided_at
