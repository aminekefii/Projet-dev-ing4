from django.db import migrations


def clear_photos(apps, schema_editor):
    # Passage au stockage S3 : les anciennes photos (dossier local) ne sont pas copiées.
    # On vide le champ pour afficher "pas de photo" plutôt qu'une image cassée.
    apps.get_model('accounts', 'Profile').objects.exclude(photo='').update(photo='')


class Migration(migrations.Migration):
    dependencies = [('accounts', '0003_profile')]

    operations = [migrations.RunPython(clear_photos, migrations.RunPython.noop)]
