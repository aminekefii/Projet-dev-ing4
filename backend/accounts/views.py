import secrets
import time

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth import password_validation
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from config.uploads import detect_type
from contact.views import error, text
from courses.models import Enrolment
from courses.views import IsStudent

from . import totp
from .models import ADMIN, STUDENT, Profile, User
from .serializers import LoginSerializer, RegisterSerializer, UserSerializer


def first_error(errors):
    """Flatten DRF errors to one message, like the frontend's ApiError(message)."""
    if isinstance(errors, dict):
        errors = next(iter(errors.values()))
    if isinstance(errors, (list, tuple)):
        return first_error(errors[0])
    return str(errors)


def validation_failed(serializer):
    errors = serializer.errors
    duplicate = any(getattr(e, 'code', None) == 'duplicate' for e in errors.get('email', []))
    return Response(
        {'detail': first_error(errors), 'errors': errors},
        status=status.HTTP_409_CONFLICT if duplicate else status.HTTP_400_BAD_REQUEST,
    )


@method_decorator(ensure_csrf_cookie, name='dispatch')
class CsrfView(APIView):
    """GET once before posting: sets the csrftoken cookie the frontend sends back as X-CSRFToken."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response(status=status.HTTP_204_NO_CONTENT)


# DRF only checks CSRF for already-signed-in users; protect sign up / sign in too.
@method_decorator(csrf_protect, name='dispatch')
class RegisterView(APIView):
    """Creates a student account and signs it in."""

    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return validation_failed(serializer)
        with transaction.atomic():
            user = serializer.save()
            user.groups.add(Group.objects.get(name=STUDENT))
        # Not signed in yet: the account is usable once the authenticator code is confirmed.
        return Response({'setup': begin_setup(request, user)}, status=status.HTTP_201_CREATED)


PENDING = 'pending_setup_user'
# A setup left unfinished (shared computer) cannot be picked up by the next person after this delay.
SETUP_MINUTES = 15


def begin_setup(request, user):
    """Starts (or resumes) the authenticator setup of this user in this browser session."""
    request.session.cycle_key()  # new session key: a cookie planted earlier cannot follow the setup
    request.session[PENDING] = {'user': user.id, 'at': int(timezone.now().timestamp())}
    return totp.setup_payload(totp.start_setup(user))


def pending_user(request):
    pending = request.session.get(PENDING)
    if not isinstance(pending, dict):
        return None
    if timezone.now().timestamp() - pending.get('at', 0) > SETUP_MINUTES * 60:
        request.session.pop(PENDING, None)
        return None
    return User.objects.filter(pk=pending.get('user'), is_active=True).first()


class AuthenticatorSetupView(APIView):
    """GET /api/auth/authenticator/setup/ : the pending setup again (page refreshed)."""

    permission_classes = [AllowAny]

    def get(self, request):
        user = pending_user(request)
        if user is None or totp.has_confirmed(user):
            return error('No authenticator setup in progress.', status.HTTP_404_NOT_FOUND)
        return Response({'setup': totp.setup_payload(totp.start_setup(user))})


@method_decorator(csrf_protect, name='dispatch')
class AuthenticatorConfirmView(APIView):
    """POST /api/auth/authenticator/confirm/ {code} : finishes the setup and signs in."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'authenticator'

    def post(self, request):
        user = pending_user(request)
        if user is None or totp.has_confirmed(user):
            return error('Your setup session has expired. Sign in to continue.')
        auth = totp.start_setup(user)
        result = totp.check_code(auth, request.data.get('code'))
        if result == 'locked':
            return error('Too many attempts. Try again in 15 minutes.')
        if result == 'wrong':
            return error('That code is not correct. Check the app and try again.')
        auth.confirmed_at = timezone.now()
        auth.save(update_fields=['confirmed_at'])
        login(request, user)  # keeps the session data, so the pending key is removed below
        request.session.pop(PENDING, None)
        return Response(UserSerializer(user).data)


@method_decorator(csrf_protect, name='dispatch')
class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        if not serializer.is_valid():
            return validation_failed(serializer)
        user = authenticate(request, email=serializer.validated_data['email'].lower(), password=serializer.validated_data['password'])
        if user is None:
            return Response({'detail': 'Invalid email or password.'}, status=status.HTTP_401_UNAUTHORIZED)
        # Students set up the authenticator app once (new account not finished, or older account).
        if user.role != ADMIN and not totp.has_confirmed(user):
            return Response({'detail': 'Set up your authenticator app to finish signing in.',
                             'setup': begin_setup(request, user)}, status=status.HTTP_409_CONFLICT)
        login(request, user)
        request.session.pop(PENDING, None)  # an unfinished setup of someone else ends here
        return Response(UserSerializer(user).data)


@method_decorator(csrf_protect, name='dispatch')
class PasswordResetView(APIView):
    """POST /api/auth/password-reset/ {email, code, password} : new password with the authenticator code."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'authenticator'
    FAILED = 'The email or code is not correct.'

    def post(self, request):
        password = request.data.get('password')
        password = password if isinstance(password, str) else ''
        # 1. Password rules first, the same for everyone: never reveals an account, never uses up a code.
        try:
            password_validation.validate_password(password)
        except DjangoValidationError as e:
            return error(e.messages[0])
        # 2. Active account with a confirmed authenticator, 3. right code: one message for every failure.
        email = request.data.get('email')
        user = User.objects.filter(email__iexact=email.strip(), is_active=True).first() if isinstance(email, str) else None
        if user is None or not totp.has_confirmed(user):
            return error(self.FAILED)
        if totp.check_code(user.authenticator, request.data.get('code')) != 'ok':
            return error(self.FAILED)
        # 4. New password: other sessions of this user stop working (their session hash no longer matches).
        user.set_password(password)
        user.save(update_fields=['password'])
        return Response({'message': 'Password changed. Sign in with your new password.'})


class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class VerifyPasswordView(APIView):
    """Re-checks the signed-in user's password before sensitive actions (enrolment, voucher approval)."""

    def post(self, request):
        if not request.user.check_password(request.data.get('password') or ''):
            return Response({'detail': 'Wrong password.'}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    """The signed-in user, or 403 when nobody is signed in."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


# ---------- Profile (students) ----------

PHOTO_MAX_BYTES = 5 * 1024 * 1024  # 5 MB, as v1
PHOTO_TYPES = ('jpg', 'png', 'webp')


def profile_json(user, profile):
    """Same shape as ProfileView in frontend/src/api/profile.ts."""
    return {
        'user': UserSerializer(user).data,
        'studentId': f'TU-{user.id:05d}',
        'phone': profile.phone,
        'address': profile.address,
        'photo': profile.photo.url if profile.photo else None,
        'earnedCount': Enrolment.objects.filter(user=user, status='earned').count(),
        'memberSince': user.date_joined.year,
    }


class ProfileView(APIView):
    """GET /api/auth/profile/ : the student's profile. POST : save phone and address."""

    permission_classes = [IsStudent]

    def get(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        return Response(profile_json(request.user, profile))

    def post(self, request):
        data = request.data
        # Un champ absent garde sa valeur ; un champ qui n'est pas du texte est refusé.
        if not isinstance(data, dict) or any(k in data and not isinstance(data[k], str) for k in ('phone', 'address')):
            return error('Could not save your profile. Please try again.')
        profile, _ = Profile.objects.get_or_create(user=request.user)
        phone = text(data, 'phone') if 'phone' in data else profile.phone
        address = text(data, 'address') if 'address' in data else profile.address
        if len(phone) > 50:
            return error('Phone number is too long (max 50 characters).')
        if len(address) > 255:
            return error('Address is too long (max 255 characters).')
        profile.phone, profile.address = phone, address
        profile.save()
        return Response({'message': 'Profile saved.'})


class ProfilePhotoView(APIView):
    """POST /api/auth/profile/photo/ (field "photo") : replaces the profile photo."""

    permission_classes = [IsStudent]

    def post(self, request):
        file = request.FILES.get('photo')
        if not isinstance(file, UploadedFile):
            return error('Upload failed. Please try again.')
        if file.size > PHOTO_MAX_BYTES:
            return error('The file is too large (max 5 MB).')
        ext = detect_type(file.read(12))
        file.seek(0)
        if ext not in PHOTO_TYPES:
            return error('Unsupported format. Use JPG, PNG or WEBP.')

        profile, _ = Profile.objects.get_or_create(user=request.user)
        old = profile.photo.name
        try:
            profile.photo.save(f'user_{request.user.id}_{int(time.time())}_{secrets.token_hex(4)}.{ext}', file,
                               save=True)
        except Exception:
            # Fichier envoyé mais ligne non enregistrée : on retire le fichier pour ne pas laisser d'orphelin.
            if profile.photo.name and profile.photo.name != old:
                default_storage.delete(profile.photo.name)
            raise
        if old:
            default_storage.delete(old)  # no error if it is already gone
        return Response({'message': 'Photo updated.'})
