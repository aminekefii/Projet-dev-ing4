from django.conf import settings
from django.db import models

PENDING = 'pending'
APPROVED = 'approved'
REJECTED = 'rejected'
# État dérivé uniquement : jamais stocké dans VoucherRequest.status.
EARNED = 'earned'


class VoucherRequest(models.Model):
    STATUSES = [(PENDING, 'Pending'), (APPROVED, 'Approved'), (REJECTED, 'Rejected')]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='voucher_requests')
    certification = models.ForeignKey('courses.Certification', on_delete=models.CASCADE,
                                      related_name='voucher_requests')
    status = models.CharField(max_length=20, choices=STATUSES, default=PENDING)
    requested_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'certification'], name='unique_voucher_per_user_cert'),
        ]

    def __str__(self):
        return f'{self.user} - {self.certification.code} ({self.status})'
