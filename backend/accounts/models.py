"""
accounts app
------------
Owns identity: who the user is, what role they hold, and a system-wide
audit trail. Role-based permissions (Section 1 of the master spec) are
implemented as a `role` field on User rather than Django Groups, because
the rule engine and views need a single, simple field to branch on
(`request.user.role == User.Role.INSPECTOR`), while Django's built-in
permission system still handles model-level permissions underneath.
"""
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        INSPECTOR = "INSPECTOR", "Inspector / Enforcement Officer"
        REVIEWER = "REVIEWER", "Reviewer / Supervisor"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.INSPECTOR)
    phone_number = models.CharField(max_length=20, blank=True)
    is_active_officer = models.BooleanField(
        default=True,
        help_text="Set False to disable an account without deleting inspection history.",
    )

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.role})"

    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN

    @property
    def is_inspector(self):
        return self.role == self.Role.INSPECTOR

    @property
    def is_reviewer(self):
        return self.role == self.Role.REVIEWER


class InspectorProfile(models.Model):
    """
    Extra fields specific to enforcement officers. Kept separate from
    User so ADMIN/REVIEWER accounts don't carry unused inspector fields.
    """
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="inspector_profile")
    badge_number = models.CharField(max_length=50, unique=True)
    jurisdiction = models.CharField(max_length=255, help_text="District / zone / circle of operation")
    designation = models.CharField(max_length=100, blank=True)
    office_address = models.TextField(blank=True)

    def __str__(self):
        return f"Inspector {self.badge_number} — {self.user.get_full_name() or self.user.username}"


class AuditLog(models.Model):
    """
    Append-only trail for every state-changing action in the system.
    Section 26 (Security) and Section 17 (Human-in-the-loop) both depend
    on this: reviewers accepting/rejecting AI findings, admins editing
    rules, inspectors creating inspections — all recorded here.

    Written to from two places:
      1. accounts.middleware.AuditLogMiddleware for generic request-level logging
      2. Explicit AuditLog.objects.create(...) calls in views/services for
         business-meaningful events (e.g. "violation reviewed")
    """

    class Action(models.TextChoices):
        CREATE = "CREATE", "Create"
        UPDATE = "UPDATE", "Update"
        DELETE = "DELETE", "Delete"
        REVIEW = "REVIEW", "Review decision"
        LOGIN = "LOGIN", "Login"
        LOGOUT = "LOGOUT", "Logout"
        SCAN = "SCAN", "Scan triggered"
        REPORT_GENERATED = "REPORT_GENERATED", "Report generated"
        OTHER = "OTHER", "Other"

    actor = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_logs"
    )
    action = models.CharField(max_length=30, choices=Action.choices)
    target_model = models.CharField(max_length=100, blank=True)
    target_id = models.CharField(max_length=50, blank=True)
    meta = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["target_model", "target_id"]),
            models.Index(fields=["actor", "timestamp"]),
        ]

    def __str__(self):
        return f"[{self.timestamp:%Y-%m-%d %H:%M}] {self.actor} {self.action} {self.target_model}:{self.target_id}"
