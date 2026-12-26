from django.contrib import admin
from .models import OCRResult


@admin.register(OCRResult)
class OCRResultAdmin(admin.ModelAdmin):
    list_display = ("id", "product_image", "engine", "language", "confidence")
    list_filter = ("engine", "language")
