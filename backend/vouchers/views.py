from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from contact.views import IsAdmin
from courses.models import Certification, Enrolment
from courses.views import IsStudent, cert_json, error
from whitetest.services import has_passed, is_available

from .models import APPROVED, EARNED, PENDING, REJECTED, VoucherRequest
from .services import ActionNotAllowed, VoucherGone, apply_action, request_voucher

NOT_ALLOWED = 'This request cannot be changed that way.'
WRONG_PASSWORD = 'Incorrect admin password — the voucher was not approved.'


def white_test_state(user, cert):
    if has_passed(user, cert):
        return 'passed'
    return 'not_passed' if is_available(cert) else 'unavailable'


def derived_state(voucher, earned_pairs):
    """Même règle que services.state, sans requête par ligne."""
    if (voucher.user_id, voucher.certification_id) in earned_pairs:
        return EARNED
    return voucher.status


# ---------- Étudiant ----------

class StudentListView(APIView):
    """GET /api/vouchers/ : les certifications prêtes pour un bon, avec l'état de la demande."""

    permission_classes = [IsStudent]

    def get(self, request):
        vouchers = {v.certification_id: v for v in request.user.voucher_requests.all()}
        enrolments = request.user.enrolments.select_related('certification').order_by('-enrolled_at', '-id')
        rows = []
        for e in enrolments:
            voucher = vouchers.get(e.certification_id)
            if e.progress < 100 and voucher is None and e.status != 'earned':
                continue
            if e.status == 'earned':
                voucher_state = EARNED
            else:
                voucher_state = voucher.status if voucher else None
            rows.append({
                'certification': cert_json(e.certification), 'progress': e.progress,
                'voucher': voucher_state, 'whiteTest': white_test_state(request.user, e.certification),
            })
        return Response(rows)


class RequestView(APIView):
    """POST /api/vouchers/<cert_id>/request/ : le serveur revérifie toutes les règles."""

    permission_classes = [IsStudent]

    def post(self, request, cert_id):
        cert = Certification.objects.filter(pk=cert_id).first()
        if cert is None:
            return error('Certification not found.', status.HTTP_404_NOT_FOUND)
        enrolment = Enrolment.objects.filter(user=request.user, certification=cert).first()
        if enrolment is not None and enrolment.status == 'earned':
            return Response({})  # déjà obtenue : rien à changer
        existing = VoucherRequest.objects.filter(user=request.user, certification=cert).first()
        if existing is not None and existing.status in (PENDING, APPROVED):
            return Response({})  # demande déjà ouverte : inchangée, sans erreur (comme la v1)
        if enrolment is None or enrolment.progress < 100:
            return error('Finish every video to request a voucher.', status.HTTP_403_FORBIDDEN)
        if not has_passed(request.user, cert):
            return error('Pass the white test before requesting a voucher.', status.HTTP_403_FORBIDDEN)
        request_voucher(request.user, cert)
        return Response({})


# ---------- Admin ----------

class AdminListView(APIView):
    """GET /api/vouchers/admin/?filter=all|pending|approved|rejected|earned"""

    permission_classes = [IsAdmin]

    def get(self, request):
        vouchers = list(VoucherRequest.objects.select_related('user', 'certification')
                        .order_by('-requested_at', '-id'))
        earned_pairs = set(Enrolment.objects.filter(status='earned').values_list('user_id', 'certification_id'))
        items = [(v, derived_state(v, earned_pairs)) for v in vouchers]
        counts = {'all': len(items), PENDING: 0, APPROVED: 0, REJECTED: 0, EARNED: 0}
        for _, s in items:
            counts[s] += 1
        wanted = request.query_params.get('filter', 'all')
        if wanted not in counts:
            wanted = 'all'
        rows = [{
            'id': v.id, 'status': s, 'requestedAt': v.requested_at,
            'student': {'email': v.user.email, 'firstname': v.user.first_name, 'lastname': v.user.last_name},
            'certification': {'code': v.certification.code, 'name': v.certification.name,
                              'provider': v.certification.provider},
        } for v, s in items if wanted == 'all' or s == wanted]
        return Response({'rows': rows, 'counts': counts})


class AdminActionView(APIView):
    """POST /api/vouchers/admin/<id>/ avec {action, password?}"""

    permission_classes = [IsAdmin]

    def post(self, request, voucher_id):
        voucher = VoucherRequest.objects.filter(pk=voucher_id).first()
        if voucher is None:
            return error('Voucher request not found.', status.HTTP_404_NOT_FOUND)
        data = request.data
        if not hasattr(data, 'get'):  # corps JSON qui n'est pas un objet
            return error(NOT_ALLOWED)
        action = data.get('action')
        if not isinstance(action, str):
            return error(NOT_ALLOWED)
        if action == 'approve':
            password = data.get('password')
            if not isinstance(password, str) or password == '' or not request.user.check_password(password):
                return error(WRONG_PASSWORD)
        try:
            apply_action(voucher, action)
        except VoucherGone:
            return error('Voucher request not found.', status.HTTP_404_NOT_FOUND)
        except ActionNotAllowed:
            return error(NOT_ALLOWED)
        return Response({})
