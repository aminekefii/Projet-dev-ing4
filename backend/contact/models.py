from django.db import models

UNREAD = 'unread'
READ = 'read'


class ContactMessage(models.Model):
    """A message sent from the public contact form (v1 table contact_messages)."""

    STATUSES = [(UNREAD, 'Unread'), (READ, 'Read')]

    name = models.CharField(max_length=100)
    surname = models.CharField(max_length=100)
    email = models.CharField(max_length=255)
    message = models.TextField()
    status = models.CharField(max_length=10, choices=STATUSES, default=UNREAD, db_index=True)
    submitted_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-submitted_at', '-id']

    def __str__(self):
        return f'{self.name} {self.surname} <{self.email}>'
