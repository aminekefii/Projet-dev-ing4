"""Lecture d'un dossier de cours (format de la v1 : "1. Section/1. Titre.mp4" + "1. Titre.srt")."""
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

NUMBERED_DIR = re.compile(r'^(\d+)\.\s*(.+)$')
NUMBERED_VIDEO = re.compile(r'^(\d+)\.\s*(.+)\.mp4$', re.IGNORECASE)
SRT_TIME = re.compile(r'(\d{2}:\d{2}:\d{2}),(\d{3})')


def slugify(text):
    """ASCII, minuscules, tout le reste devient '-' (même règle que la v1)."""
    ascii_text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]+', '-', ascii_text.lower()).strip('-')


def srt_to_vtt(data):
    """Sous-titres SRT -> WebVTT (le seul format lu par <track>). BOM et fins de ligne Windows acceptés."""
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:  # anciens sous-titres Windows (accents en cp1252)
        text = data.decode('cp1252', errors='replace')
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    lines = [SRT_TIME.sub(r'\1.\2', line) if '-->' in line else line for line in text.split('\n')]
    return ('WEBVTT\n\n' + '\n'.join(lines)).encode('utf-8')


@dataclass
class VideoSpec:
    position: int
    title: str
    mp4: Path
    srt: Path | None
    filename: str
    subtitle_filename: str


@dataclass
class SectionSpec:
    position: int
    title: str
    folder_key: str
    videos: list = field(default_factory=list)


def numbered(paths, pattern):
    """(numéro, titre, chemin) des entrées dont le nom suit le motif, triées par numéro."""
    found = []
    for path in paths:
        match = pattern.match(path.name)
        if match:
            found.append((int(match.group(1)), match.group(2).strip(), path))
    return sorted(found, key=lambda item: item[0])


def scan_course(folder):
    """Les sections et vidéos d'un dossier de cours ; le reste (.html, .txt…) est ignoré."""
    sections = []
    for s_pos, s_title, s_path in numbered((p for p in Path(folder).iterdir() if p.is_dir()), NUMBERED_DIR):
        section = SectionSpec(s_pos, s_title, f'{s_pos:02d}-{slugify(s_title)}')
        for v_pos, v_title, mp4 in numbered((p for p in s_path.iterdir() if p.is_file()), NUMBERED_VIDEO):
            srt = mp4.with_suffix('.srt')
            base = f'{v_pos:02d}-{slugify(v_title)}'
            section.videos.append(VideoSpec(
                v_pos, v_title, mp4, srt if srt.is_file() else None,
                f'{base}.mp4', f'{base}.vtt' if srt.is_file() else '',
            ))
        if section.videos:
            sections.append(section)
    return sections
