"""Compteurs des tableaux de bord (v1 : dashboard.php, admin-dashboard.php, admin-stats.php)."""
from django.db.models import Count, Exists, OuterRef

from accounts.models import ADMIN, User
from contact.models import UNREAD, ContactMessage
from courses.models import Certification, Enrolment
from vouchers.models import PENDING, VoucherRequest
from whitetest.models import Attempt
from whitetest.services import close_all_expired, close_expired

TOP_SIZE = 5


def student_users():
    # Même règle que User.role : ni superutilisateur ni membre du groupe admin.
    return User.objects.exclude(is_superuser=True).exclude(groups__name=ADMIN)


def ready_enrolments(qs):
    """Prêt pour l'examen : 100 %, pas encore obtenue, test blanc réussi."""
    passed = Attempt.objects.filter(user=OuterRef('user'), certification=OuterRef('certification'), passed=True)
    return qs.filter(progress__gte=100, status='in_progress').filter(Exists(passed))


def student_dashboard(user):
    mine = Enrolment.objects.filter(user=user)
    # Une tentative expirée mais jamais close peut être réussie : on la clôt avant de compter.
    for enrolment in mine.filter(progress__gte=100, status='in_progress').select_related('certification'):
        close_expired(user, enrolment.certification)
    return {
        'displayName': user.first_name or user.email.split('@')[0] or user.email,
        'email': user.email,
        'earned': mine.filter(status='earned').count(),
        'inProgress': mine.filter(status='in_progress').count(),
        'examReady': ready_enrolments(mine).count(),
    }


def admin_dashboard():
    return {
        'pendingVouchers': VoucherRequest.objects.filter(status=PENDING).count(),
        'students': student_users().count(),
        'enrolments': Enrolment.objects.count(),
        'unreadMessages': ContactMessage.objects.filter(status=UNREAD).count(),
    }


def bar_pct(count, highest):
    """Largeur de la barre en %, arrondie au-dessus pour les demis (comme Math.round, pas l'arrondi bancaire)."""
    return int(100 * count / highest + 0.5)


def top_certifications():
    rows = list(Certification.objects.annotate(count=Count('enrolments')).order_by('-count', 'code')[:TOP_SIZE])
    highest = max(1, rows[0].count if rows else 0)
    return [
        {'code': c.code, 'name': c.name, 'provider': c.provider, 'count': c.count,
         'barPct': bar_pct(c.count, highest)}
        for c in rows
    ]


def admin_stats():
    close_all_expired()
    enrolments = Enrolment.objects.all()
    return {
        'students': student_users().count(),
        'catalogSize': Certification.objects.count(),
        'enrolments': enrolments.count(),
        'inProgress': enrolments.filter(status='in_progress').count(),
        'earned': enrolments.filter(status='earned').count(),
        'examReady': ready_enrolments(enrolments).count(),
        'vouchers': VoucherRequest.objects.count(),
        'pendingVouchers': VoucherRequest.objects.filter(status=PENDING).count(),
        'top': top_certifications(),
    }
