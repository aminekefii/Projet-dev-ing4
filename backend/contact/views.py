from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import ADMIN, STUDENT

from .models import READ, UNREAD, ContactMessage

FILTERS = ('all', UNREAD, READ)


class IsAdmin(BasePermission):
    message = 'You do not have access to this page.'

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == ADMIN


class CsrfAlwaysSessionAuthentication(SessionAuthentication):
    """DRF only checks CSRF for signed-in users; the public form must check it for visitors too."""

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            self.enforce_csrf(request)
        return result


def text(data, key):
    value = data.get(key)
    return value.strip() if isinstance(value, str) else ''


def message_json(m):
    """Same shape as the ContactMessage interface in frontend/src/api/types.ts."""
    return {
        'id': m.id, 'name': m.name, 'surname': m.surname, 'email': m.email,
        'message': m.message, 'status': m.status, 'submittedAt': m.submitted_at,
    }


def error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({'detail': message}, status=code)


class MessagesView(APIView):
    """POST /api/messages/ : the public contact form. GET /api/messages/?filter= : the admin inbox."""

    authentication_classes = [CsrfAlwaysSessionAuthentication]

    def get_permissions(self):
        return [AllowAny()] if self.request.method == 'POST' else [IsAdmin()]

    def post(self, request):
        user = request.user
        # A JSON list, string or number is not a form: treat it as empty (400, not a crash).
        data = request.data if isinstance(request.data, dict) else {}
        if user.is_authenticated and user.role == STUDENT:
            # Trust the account, not the form (v1: the fields are read-only for students).
            name, surname, email = user.first_name.strip(), user.last_name.strip(), user.email.strip()
        else:
            name, surname, email = text(data, 'name'), text(data, 'surname'), text(data, 'email')
        message = text(data, 'message')

        if not (name and surname and email and message):
            return error('Please fill in all fields.')
        try:
            validate_email(email)
        except ValidationError:
            return error('Please enter a valid email address.')

        ContactMessage.objects.create(name=name[:100], surname=surname[:100], email=email[:255], message=message)
        return Response({}, status=status.HTTP_201_CREATED)

    def get(self, request):
        wanted = request.query_params.get('filter', 'all')
        if wanted not in FILTERS:
            wanted = 'all'
        rows = ContactMessage.objects.all()
        unread = rows.filter(status=UNREAD).count()
        total = rows.count()
        if wanted != 'all':
            rows = rows.filter(status=wanted)
        return Response({
            'rows': [message_json(m) for m in rows],
            'counts': {'all': total, 'unread': unread, 'read': total - unread},
        })


class MessageDetailView(APIView):
    """GET /api/messages/<id>/ : opening a message marks it read (as v1)."""

    permission_classes = [IsAdmin]

    def get(self, request, message_id):
        m = ContactMessage.objects.filter(pk=message_id).first()
        if m is None:
            return error('Message not found.', status.HTTP_404_NOT_FOUND)
        if m.status == UNREAD:
            m.status = READ
            m.save(update_fields=['status'])
        return Response(message_json(m))


class MarkUnreadView(APIView):
    """POST /api/messages/<id>/mark-unread/ : unknown ids are ignored (as v1)."""

    permission_classes = [IsAdmin]

    def post(self, request, message_id):
        ContactMessage.objects.filter(pk=message_id).update(status=UNREAD)
        return Response(status=status.HTTP_204_NO_CONTENT)


class DeleteMessageView(APIView):
    """POST /api/messages/<id>/delete/ : unknown ids are ignored (as v1)."""

    permission_classes = [IsAdmin]

    def post(self, request, message_id):
        ContactMessage.objects.filter(pk=message_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
