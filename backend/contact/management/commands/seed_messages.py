from django.core.management.base import BaseCommand

from contact.models import ContactMessage


class Command(BaseCommand):
    help = 'Creates the demo contact message (same as frontend/src/api/fixtures.ts).'

    def handle(self, *args, **options):
        _, created = ContactMessage.objects.get_or_create(
            email='sarra.benali@example.com',
            message='Hello,\nI would like to know when the next PCAP exam session is planned.\nThank you.',
            defaults={'name': 'Sarra', 'surname': 'Ben Ali'},
        )
        self.stdout.write('Demo message created.' if created else 'Demo message already there.')
