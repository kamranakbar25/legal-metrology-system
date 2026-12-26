from django.contrib import admin
from .models import Scan


@admin.register(Scan)
class ScanAdmin(admin.ModelAdmin):
    list_display = ("id", "product", "stage", "progress_pct", "started_at", "finished_at")
    list_filter = ("stage",)
