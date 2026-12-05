"""Fichiers des cours dans le bucket privé (tekup-courses) : <media_path>/<dossier de section>/<fichier>."""
from django.conf import settings

from config.storage import s3_client


def course_key(video, filename):
    cert = video.section.certification
    return f'{cert.media_path}/{video.section.folder}/{filename}'


def video_key(video):
    return course_key(video, video.filename)


def subtitle_key(video):
    return course_key(video, video.subtitle_filename)


def signed_video_url(key):
    """Lien GET signé, valable COURSE_LINK_SECONDS, pour l'adresse que le navigateur utilise (S3_PUBLIC_URL).

    Le navigateur réutilise ce lien à chaque saut dans la vidéo : il doit durer plus longtemps qu'une leçon.
    """
    return s3_client(public=True).generate_presigned_url(
        'get_object', Params={'Bucket': settings.S3_COURSES_BUCKET, 'Key': key},
        ExpiresIn=settings.COURSE_LINK_SECONDS,
    )
