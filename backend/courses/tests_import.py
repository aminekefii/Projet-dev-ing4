import shutil
import tempfile
from io import StringIO
from pathlib import Path

from django.core.files.storage import storages
from django.core.management import CommandError, call_command
from django.test import TestCase

from accounts.models import User

from .importer import slugify, srt_to_vtt
from .models import Certification, CourseSection, CourseVideo, Enrolment, VideoProgress

SRT_BOM_CRLF = '﻿1\r\n00:00:00,360 --> 00:00:02,430\r\nSo our time\r\n'.encode('utf-8')


class SlugAndSubtitleTests(TestCase):
    def test_slugify_cases(self):
        # Mêmes cas que slugify() de la v1 (../Project/import-course.php).
        cases = {
            'Introduction': 'introduction',
            '1. Roadmap of the Course': '1-roadmap-of-the-course',
            'Control Flow – loops and conditional blocks': 'control-flow-loops-and-conditional-blocks',
            'Data Types, Evaluations, and Basic IO Operations': 'data-types-evaluations-and-basic-io-operations',
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(slugify(raw), expected)

    def test_srt_to_vtt(self):
        self.assertEqual(srt_to_vtt(SRT_BOM_CRLF), b'WEBVTT\n\n1\n00:00:00.360 --> 00:00:02.430\nSo our time\n')

    def test_srt_to_vtt_accepts_windows_1252(self):
        self.assertIn('café'.encode('utf-8'), srt_to_vtt(b'1\n00:00:01,000 --> 00:00:02,000\ncaf\xe9\n'))

    def test_srt_to_vtt_keeps_commas_in_text(self):
        srt = b'1\n00:00:01,000 --> 00:00:02,000\nHello, world 00:00:03,000\n'
        self.assertIn(b'Hello, world 00:00:03,000', srt_to_vtt(srt))


class ImportCourseTests(TestCase):
    def setUp(self):
        self.cert = Certification.objects.create(code='PCEP', name='PCEP', provider='Python Institute',
                                                 category='technical')
        self.folder = Path(tempfile.mkdtemp(prefix='course-import-'))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        intro = self.folder / '1. Introduction'
        data = self.folder / '2. Data Types'
        intro.mkdir()
        data.mkdir()
        (intro / '1. Roadmap of the Course.mp4').write_bytes(b'video-1')
        (intro / '1. Roadmap of the Course.srt').write_bytes(SRT_BOM_CRLF)
        (intro / '2. Python Versions.mp4').write_bytes(b'video-2')
        (intro / '3.1 cpython.html').write_text('<a href="x">x</a>')
        (data / '1. Unary and Bitwise.mp4').write_bytes(b'video-3')
        (data / '1. Unary and Bitwise.srt').write_bytes(b'1\n00:00:00,000 --> 00:00:01,000\nHi\n')
        (self.folder / 'Bonus Resources.txt').write_text('links')
        self.storage = storages['courses']

    def tearDown(self):
        for key in ['pcep/01-introduction/01-roadmap-of-the-course.mp4', 'pcep/01-introduction/01-roadmap-of-the-course.vtt',
                    'pcep/01-introduction/02-python-versions.mp4', 'pcep/02-data-types/01-unary-and-bitwise.mp4',
                    'pcep/02-data-types/01-unary-and-bitwise.vtt']:
            if self.storage.exists(key):
                self.storage.delete(key)

    def run_import(self, folder=None, code='PCEP'):
        out = StringIO()
        call_command('import_course', str(folder or self.folder), code, stdout=out)
        return out.getvalue()

    def test_import_creates_sections_and_videos(self):
        self.run_import()
        self.cert.refresh_from_db()
        self.assertEqual(self.cert.media_path, 'pcep')
        sections = list(CourseSection.objects.filter(certification=self.cert).order_by('position'))
        self.assertEqual([(s.position, s.title, s.folder) for s in sections],
                         [(1, 'Introduction', '01-introduction'), (2, 'Data Types', '02-data-types')])
        videos = list(CourseVideo.objects.filter(section=sections[0]).order_by('position'))
        self.assertEqual([(v.position, v.title, v.filename, v.subtitle_filename) for v in videos], [
            (1, 'Roadmap of the Course', '01-roadmap-of-the-course.mp4', '01-roadmap-of-the-course.vtt'),
            (2, 'Python Versions', '02-python-versions.mp4', ''),
        ])
        self.assertEqual(CourseVideo.objects.filter(section=sections[1]).count(), 1)
        with self.storage.open('pcep/01-introduction/01-roadmap-of-the-course.mp4', 'rb') as f:
            self.assertEqual(f.read(), b'video-1')
        with self.storage.open('pcep/01-introduction/01-roadmap-of-the-course.vtt', 'rb') as f:
            self.assertTrue(f.read().startswith(b'WEBVTT'))
        self.assertFalse(self.storage.exists('pcep/01-introduction/02-python-versions.vtt'))

    def test_import_replaces_seed_sections(self):
        old = CourseSection.objects.create(certification=self.cert, position=1, title='Getting started',
                                           folder='01-getting-started')
        old_video = CourseVideo.objects.create(section=old, position=1, title='Welcome', filename='01-welcome.mp4')
        user = User.objects.create_user('s@x.de', 'blue-falcon-42', first_name='S', last_name='T')
        VideoProgress.objects.create(user=user, video=old_video)
        self.run_import()
        self.assertFalse(CourseSection.objects.filter(folder='01-getting-started').exists())
        self.assertFalse(VideoProgress.objects.filter(video_id=old_video.id).exists())

    def test_reimport_keeps_ids_and_progress(self):
        self.run_import()
        ids = sorted(CourseVideo.objects.values_list('id', flat=True))
        first = CourseVideo.objects.get(filename='01-roadmap-of-the-course.mp4')
        user = User.objects.create_user('s@x.de', 'blue-falcon-42', first_name='S', last_name='T')
        VideoProgress.objects.create(user=user, video=first)
        out = self.run_import()
        self.assertEqual(sorted(CourseVideo.objects.values_list('id', flat=True)), ids)
        self.assertTrue(VideoProgress.objects.filter(user=user, video=first).exists())
        self.assertIn('0 uploaded', out)

    def test_import_recomputes_progress(self):
        old = CourseSection.objects.create(certification=self.cert, position=1, title='Old', folder='01-old')
        CourseVideo.objects.create(section=old, position=1, title='Old', filename='01-old.mp4')
        user = User.objects.create_user('s@x.de', 'blue-falcon-42', first_name='S', last_name='T')
        enrolment = Enrolment.objects.create(user=user, certification=self.cert, progress=100)
        self.run_import()
        enrolment.refresh_from_db()
        self.assertEqual(enrolment.progress, 0)  # aucune des 3 nouvelles vidéos vue

    def test_import_errors(self):
        with self.assertRaises(CommandError):
            self.run_import(folder=self.folder / 'missing')
        with self.assertRaises(CommandError):
            self.run_import(code='NOPE')
        empty = Path(tempfile.mkdtemp(prefix='course-empty-'))
        self.addCleanup(shutil.rmtree, empty, ignore_errors=True)
        with self.assertRaises(CommandError):
            self.run_import(folder=empty)

    def test_seed_courses_leaves_imported_cert_alone(self):
        self.run_import()
        call_command('seed_courses', stdout=StringIO())
        folders = set(CourseSection.objects.filter(certification__code='PCEP').values_list('folder', flat=True))
        self.assertEqual(folders, {'01-introduction', '02-data-types'})

    def test_import_refuses_two_videos_with_the_same_key(self):
        (self.folder / '1. Introduction' / '1. Roadmap of the Course!.mp4').write_bytes(b'other')
        with self.assertRaisesRegex(CommandError, '01-roadmap-of-the-course.mp4'):
            self.run_import()
        self.assertFalse(CourseSection.objects.exists())

    def test_import_refuses_two_sections_with_the_same_key(self):
        twin = self.folder / '1. Introduction!'
        twin.mkdir()
        (twin / '1. Other.mp4').write_bytes(b'other')
        with self.assertRaisesRegex(CommandError, '01-introduction'):
            self.run_import()

    def test_reimport_uploads_changed_subtitles_of_same_size(self):
        self.run_import()
        srt = self.folder / '2. Data Types' / '1. Unary and Bitwise.srt'
        srt.write_bytes(b'1\n00:00:00,000 --> 00:00:01,000\nHo\n')
        self.run_import()
        with self.storage.open('pcep/02-data-types/01-unary-and-bitwise.vtt', 'rb') as f:
            self.assertIn(b'Ho', f.read())

    def test_reimport_deletes_files_of_removed_videos(self):
        self.run_import()
        (self.folder / '1. Introduction' / '1. Roadmap of the Course.mp4').unlink()
        (self.folder / '1. Introduction' / '1. Roadmap of the Course.srt').unlink()
        self.run_import()
        self.assertFalse(self.storage.exists('pcep/01-introduction/01-roadmap-of-the-course.mp4'))
        self.assertFalse(self.storage.exists('pcep/01-introduction/01-roadmap-of-the-course.vtt'))
        self.assertTrue(self.storage.exists('pcep/01-introduction/02-python-versions.mp4'))


class SeedCoursesTests(TestCase):
    def test_demo_progress_matches_watched_videos(self):
        for email in ('user1@tek-up.de', 'user2@tek-up.de'):
            User.objects.create_user(email, 'blue-falcon-42', first_name='U', last_name='T')
        call_command('seed_courses', stdout=StringIO())
        progress = dict(Enrolment.objects.filter(certification__code='PCAP').values_list('user__email', 'progress'))
        self.assertEqual(progress, {'user1@tek-up.de': 33, 'user2@tek-up.de': 100})  # 2 / 6 vidéos, puis toutes

    def test_only_pcep_and_pcap_are_open(self):
        call_command('seed_courses', stdout=StringIO())
        self.assertEqual(set(Certification.objects.filter(featured=True).values_list('code', flat=True)),
                         {'PCEP', 'PCAP'})

    def test_rerun_keeps_open_choice_made_in_django_admin(self):
        call_command('seed_courses', stdout=StringIO())
        Certification.objects.filter(code='AZ-900').update(featured=True)
        Certification.objects.filter(code='PCAP').update(featured=False)
        call_command('seed_courses', stdout=StringIO())
        self.assertEqual(set(Certification.objects.filter(featured=True).values_list('code', flat=True)),
                         {'PCEP', 'AZ-900'})
