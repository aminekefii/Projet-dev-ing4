from django.contrib import admin

from .models import Attempt, AttemptItem, Question


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ('certification', 'short_text', 'correct', 'active')
    list_filter = ('certification', 'active')
    search_fields = ('text',)
    list_select_related = ('certification',)

    @admin.display(description='Text')
    def short_text(self, obj):
        return obj.text[:60]


class AttemptItemInline(admin.TabularInline):
    model = AttemptItem
    extra = 0
    fields = ('position', 'text', 'answer', 'correct')
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Attempt)
class AttemptAdmin(admin.ModelAdmin):
    list_display = ('user', 'certification', 'started_at', 'submitted_at', 'correct_count', 'passed')
    list_filter = ('certification', 'passed')
    list_select_related = ('user', 'certification')
    inlines = [AttemptItemInline]

    # Les tentatives sont des archives : consultation seulement.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    # Supprimer une tentative réussie retirerait en silence l'accès au bon d'examen.
    def has_delete_permission(self, request, obj=None):
        return False
