from django.contrib import admin
from .models import Violation, Evidence, Review


class EvidenceInline(admin.TabularInline):
    model = Evidence
    extra = 0
    fields = ("product_image", "cropped_image", "bbox", "confidence")


@admin.register(Violation)
class ViolationAdmin(admin.ModelAdmin):
    list_display = ("id", "field", "severity", "confidence", "human_review_status", "created_at")
    list_filter = ("severity", "human_review_status", "confidence")
    inlines = [EvidenceInline]


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("id", "violation", "reviewer", "decision", "timestamp")
    list_filter = ("decision",)
