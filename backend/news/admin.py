from django.contrib import admin

from .models import NewsImage


@admin.register(NewsImage)
class NewsImageAdmin(admin.ModelAdmin):
    list_display = ('name', 'size_bytes', 'uploaded_at')
