from django.contrib import admin
from .models import Inspection


@admin.register(Inspection)
class InspectionAdmin(admin.ModelAdmin):
    list_display = ("id", "market_name", "location", "inspector", "date_time", "status")
    list_filter = ("status", "date_time")
    search_fields = ("market_name", "location", "seller_name", "inspector__username")
    date_hierarchy = "date_time"
