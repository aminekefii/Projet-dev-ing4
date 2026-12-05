from django.db import migrations


def open_only_python(apps, schema_editor):
    """Une seule fois : seules PCEP et PCAP restent ouvertes (AWS-CLF l'était aussi)."""
    Certification = apps.get_model('courses', 'Certification')
    Certification.objects.exclude(code__in=['PCEP', 'PCAP']).update(featured=False)


class Migration(migrations.Migration):
    dependencies = [('courses', '0001_initial')]

    operations = [migrations.RunPython(open_only_python, migrations.RunPython.noop)]
