from django.contrib import admin
from .models import ExtractedDeclaration, ComplianceCheck


@admin.register(ExtractedDeclaration)
class ExtractedDeclarationAdmin(admin.ModelAdmin):
    list_display = ("id", "product", "field_name", "value_raw", "confidence", "is_manually_edited")
    list_filter = ("field_name", "extraction_method", "is_manually_edited")
    search_fields = ("value_raw", "product__name")


@admin.register(ComplianceCheck)
class ComplianceCheckAdmin(admin.ModelAdmin):
    list_display = ("id", "product", "rule", "status", "confidence", "checked_at")
    list_filter = ("status", "confidence")
