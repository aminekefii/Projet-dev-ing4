from pathlib import Path

from django.db import models


class NewsImage(models.Model):
    """A homepage news photo. The file goes through Django's storage: the public S3 bucket (tekup-media)."""

    image = models.FileField(upload_to='news/', max_length=255)
    size_bytes = models.PositiveIntegerField()
    uploaded_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-uploaded_at', '-id']

    @property
    def name(self):
        return Path(self.image.name).name

    def __str__(self):
        return self.name
