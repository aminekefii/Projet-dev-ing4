import secrets
import time

from django.core.files.uploadedfile import UploadedFile
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from contact.views import IsAdmin, error

from .models import NewsImage

MAX_BYTES = 5 * 1024 * 1024  # 5 MB, as v1


def detect_type(head):
    """The real format from the first bytes of the file (like v1's finfo), or None."""
    if head.startswith(b'\xff\xd8\xff'):
        return 'jpg'
    if head.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if head.startswith((b'GIF87a', b'GIF89a')):
        return 'gif'
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return 'webp'
    return None


def news_json(n):
    """Same shape as the NewsImage interface in frontend/src/api/types.ts."""
    return {'id': n.id, 'name': n.name, 'url': n.image.url, 'sizeBytes': n.size_bytes, 'uploadedAt': n.uploaded_at}


class NewsListView(APIView):
    """GET /api/news/ : public, newest first. POST /api/news/ (admin) : upload one image (field "image")."""

    def get_permissions(self):
        return [AllowAny()] if self.request.method == 'GET' else [IsAdmin()]

    def get(self, request):
        return Response([news_json(n) for n in NewsImage.objects.all()])

    def post(self, request):
        file = request.FILES.get('image')
        if not isinstance(file, UploadedFile):
            return error('Please choose an image to upload.')
        if file.size > MAX_BYTES:
            return error('The file is too large (max 5 MB).')
        ext = detect_type(file.read(12))
        file.seek(0)
        if ext is None:
            return error('Unsupported format. Use JPG, PNG, WEBP or GIF.')

        news = NewsImage(size_bytes=file.size)
        news.image.save(f'news_{int(time.time())}_{secrets.token_hex(4)}.{ext}', file, save=False)
        news.save()
        return Response({'message': "Image uploaded — it's now live on the homepage."}, status=status.HTTP_201_CREATED)


class DeleteNewsView(APIView):
    """POST /api/news/<id>/delete/ (admin) : removes the stored file, then the row."""

    permission_classes = [IsAdmin]

    def post(self, request, news_id):
        news = NewsImage.objects.filter(pk=news_id).first()
        if news is None:
            return error('File not found.', status.HTTP_404_NOT_FOUND)
        news.image.delete(save=False)  # no error if the file is already gone
        news.delete()
        return Response({'message': 'Image removed.'})
