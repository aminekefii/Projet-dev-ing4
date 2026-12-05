from pathlib import Path

from django.core.files import File
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from courses.importer import scan_course, srt_to_vtt
from courses.models import Certification, CourseSection, CourseVideo, Enrolment
from courses.views import recompute_progress


class Command(BaseCommand):
    help = ('Importe un dossier de cours ("1. Section/1. Titre.mp4" + .srt) dans le bucket privé et la base. '
            'Peut être relancée : les vidéos déjà envoyées ne sont pas renvoyées, la progression des étudiants reste.')

    def add_arguments(self, parser):
        parser.add_argument('folder')
        parser.add_argument('cert_code')

    def handle(self, *args, folder, cert_code, **options):
        folder = Path(folder)
        if not folder.is_dir():
            raise CommandError(f'Folder not found: {folder}')
        cert = Certification.objects.filter(code=cert_code).first()
        if cert is None:
            raise CommandError(f'Unknown certification: {cert_code}')
        sections = scan_course(folder)
        if not sections:
            raise CommandError(f'No "N. Section" folder with "N. Title.mp4" videos in {folder}')
        check_unique_keys(sections)
        if not cert.media_path:
            cert.media_path = cert.code.lower()
            cert.save(update_fields=['media_path'])

        # 1. Fichiers -> bucket (hors transaction : c'est long, et relancer reprend où on s'est arrêté).
        storage = storages['courses']
        total_uploaded = 0
        for section in sections:
            uploaded = 0
            for video in section.videos:
                key = f'{cert.media_path}/{section.folder_key}/{video.filename}'
                if not (storage.exists(key) and storage.size(key) == video.mp4.stat().st_size):
                    with video.mp4.open('rb') as f:
                        save_exact(storage, key, File(f))
                    uploaded += 1
                if video.srt:
                    vtt = srt_to_vtt(video.srt.read_bytes())
                    vtt_key = f'{cert.media_path}/{section.folder_key}/{video.subtitle_filename}'
                    if not (storage.exists(vtt_key) and read(storage, vtt_key) == vtt):
                        save_exact(storage, vtt_key, ContentFile(vtt))
            total_uploaded += uploaded
            self.stdout.write(f'section {section.position:02d} {section.title}: '
                              f'{len(section.videos)} videos ({uploaded} uploaded)')

        # 2. Base : on synchronise (les vidéos déjà là gardent leur id, donc la progression des étudiants).
        old_keys = stored_keys(cert)
        with transaction.atomic():
            keep_sections = []
            for spec in sections:
                section = CourseSection.objects.filter(certification=cert, folder=spec.folder_key).first()
                if section is None:
                    section = CourseSection(certification=cert, folder=spec.folder_key)
                section.position, section.title = spec.position, spec.title
                section.save()
                keep_sections.append(section.id)
                keep_videos = []
                for v in spec.videos:
                    video = CourseVideo.objects.filter(section=section, filename=v.filename).first()
                    if video is None:
                        video = CourseVideo(section=section, filename=v.filename)
                    video.position, video.title, video.subtitle_filename = v.position, v.title, v.subtitle_filename
                    video.save()
                    keep_videos.append(video.id)
                CourseVideo.objects.filter(section=section).exclude(id__in=keep_videos).delete()
            CourseSection.objects.filter(certification=cert).exclude(id__in=keep_sections).delete()
            for enrolment in Enrolment.objects.filter(certification=cert).select_related('certification', 'user'):
                recompute_progress(enrolment)

        # 3. Fichiers des vidéos retirées du cours : supprimés du bucket.
        for key in old_keys - stored_keys(cert):
            if storage.exists(key):
                storage.delete(key)

        videos =sum(len(s.videos) for s in sections)
        self.stdout.write(self.style.SUCCESS(
            f'{cert.code}: {len(sections)} sections, {videos} videos, {total_uploaded} uploaded'))


def check_unique_keys(sections):
    """Deux dossiers ou deux vidéos qui donnent la même clé s'écraseraient dans le bucket : on refuse."""
    seen = set()
    for section in sections:
        if section.folder_key in seen:
            raise CommandError(f'Two section folders give the same key: {section.folder_key}')
        seen.add(section.folder_key)
        names = set()
        for video in section.videos:
            if video.filename in names:
                raise CommandError(f'Two videos in "{section.title}" give the same key: {video.filename}')
            names.add(video.filename)


def stored_keys(cert):
    """Clés du bucket utilisées par les vidéos de la certification en base."""
    keys = set()
    for video in CourseVideo.objects.filter(section__certification=cert).select_related('section'):
        for name in (video.filename, video.subtitle_filename):
            if name:
                keys.add(f'{cert.media_path}/{video.section.folder}/{name}')
    return keys


def read(storage, key):
    with storage.open(key, 'rb') as f:
        return f.read()


def save_exact(storage, key, content):
    """Enregistre sous la clé exacte (remplace un objet incomplet d'un import interrompu)."""
    if storage.exists(key):
        storage.delete(key)
    name = storage.save(key, content)
    if name != key:
        raise CommandError(f'Storage renamed {key} to {name}')
