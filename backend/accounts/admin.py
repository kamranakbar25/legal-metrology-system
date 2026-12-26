from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import User, InspectorProfile, AuditLog


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ("username", "email", "role", "is_active_officer", "is_staff")
    list_filter = ("role", "is_active_officer", "is_staff")
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("Role & status", {"fields": ("role", "phone_number", "is_active_officer")}),
    )


@admin.register(InspectorProfile)
class InspectorProfileAdmin(admin.ModelAdmin):
    list_display = ("badge_number", "user", "jurisdiction", "designation")
    search_fields = ("badge_number", "user__username", "jurisdiction")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "actor", "action", "target_model", "target_id")
    list_filter = ("action", "target_model")
    search_fields = ("target_id", "actor__username")
    readonly_fields = [f.name for f in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False  # audit logs are system-written only

    def has_change_permission(self, request, obj=None):
        return False
