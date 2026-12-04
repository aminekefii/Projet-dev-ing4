from django.contrib import admin

from .models import ContactMessage


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ('name', 'surname', 'email', 'status', 'submitted_at')
    list_filter = ('status',)
    search_fields = ('name', 'surname', 'email', 'message')
