from django.contrib import admin

from .models import VoucherRequest


@admin.register(VoucherRequest)
class VoucherRequestAdmin(admin.ModelAdmin):
    list_display = ('user', 'certification', 'status', 'requested_at')
    list_filter = ('status', 'certification')
    search_fields = ('user__email',)
    list_select_related = ('user', 'certification')
