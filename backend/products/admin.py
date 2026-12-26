from django.contrib import admin
from .models import Product, ProductImage


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 0
    fields = ("image_type", "original_file", "processed_file", "uploaded_at")
    readonly_fields = ("uploaded_at",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "brand", "category", "inspection", "is_imported")
    list_filter = ("category", "source", "is_imported")
    search_fields = ("name", "brand", "batch_number")
    inlines = [ProductImageInline]


@admin.register(ProductImage)
class ProductImageAdmin(admin.ModelAdmin):
    list_display = ("id", "product", "image_type", "uploaded_at")
    list_filter = ("image_type",)
