"""Authenticator app (TOTP, RFC 6238): secret, QR code and code checking.

The secret stays on the server; it is only shown inside the QR code (and as text) while the setup is pending.
"""
import base64
import io
from datetime import timedelta

import pyotp
import qrcode
import qrcode.image.svg
from django.db import transaction
from django.utils import timezone

from .models import Authenticator

ISSUER = 'TEK-UP Certified Students'
STEP_SECONDS = 30
MAX_ATTEMPTS = 5
LOCK_MINUTES = 15


def has_confirmed(user):
    return Authenticator.objects.filter(user=user, confirmed_at__isnull=False).exists()


def start_setup(user):
    """The pending (unconfirmed) authenticator of the user, created with a new secret if there is none."""
    auth, _ = Authenticator.objects.get_or_create(user=user, defaults={'secret': pyotp.random_base32()})
    return auth


def provisioning_uri(auth):
    return pyotp.TOTP(auth.secret).provisioning_uri(name=auth.user.email, issuer_name=ISSUER)


def setup_payload(auth):
    """What the setup page shows: the QR code (SVG data URI) and the key for manual entry."""
    image = qrcode.make(provisioning_uri(auth), image_factory=qrcode.image.svg.SvgPathImage)
    buffer = io.BytesIO()
    image.save(buffer)
    data = base64.b64encode(buffer.getvalue()).decode('ascii')
    return {'email': auth.user.email, 'qrSvg': f'data:image/svg+xml;base64,{data}', 'secret': auth.secret}


def check_code(auth, code, now=None):
    """'ok', 'wrong' or 'locked'. Accepts the current 30 s step and its neighbours, never a used step.

    Works on the row locked in the database (not the copy passed in), so requests sent at the same
    moment are checked one after the other: a code is used once and every wrong code is counted.
    """
    with transaction.atomic():
        row = Authenticator.objects.select_for_update().get(pk=auth.pk)
        result = _check(row, code, now or timezone.now())
    for field in ('last_used_step', 'failed_attempts', 'locked_until'):
        setattr(auth, field, getattr(row, field))
    return result


def _check(auth, code, now):
    if auth.locked_until and now < auth.locked_until:
        return 'locked'
    code = ''.join(str(code or '').split())
    step = int(now.timestamp()) // STEP_SECONDS
    totp = pyotp.TOTP(auth.secret)
    matched = None
    if len(code) == 6 and code.isdigit():
        for candidate in (step - 1, step, step + 1):
            if candidate > auth.last_used_step and totp.at(candidate * STEP_SECONDS) == code:
                matched = candidate
                break
    if matched is None:
        auth.failed_attempts += 1
        if auth.failed_attempts >= MAX_ATTEMPTS:
            auth.failed_attempts = 0
            auth.locked_until = now + timedelta(minutes=LOCK_MINUTES)
        auth.save(update_fields=['failed_attempts', 'locked_until'])
        return 'wrong'
    auth.last_used_step = matched
    auth.failed_attempts = 0
    auth.locked_until = None
    auth.save(update_fields=['last_used_step', 'failed_attempts', 'locked_until'])
    return 'ok'
