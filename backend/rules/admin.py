from django.contrib import admin
from .models import LegalRule


@admin.register(LegalRule)
class LegalRuleAdmin(admin.ModelAdmin):
    list_display = (
        "rule_id", "title", "category", "severity_default",
        "notification_number", "effective_date", "is_active",
    )
    list_filter = ("category", "severity_default", "is_active")
    search_fields = ("rule_id", "title", "legal_reference", "notification_number")
