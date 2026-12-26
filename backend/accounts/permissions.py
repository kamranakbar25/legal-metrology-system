"""
accounts/permissions.py
--------------------------
Role-based permission classes (Section 1 of the master spec). Kept
simple and composable — most viewsets combine `IsAuthenticated` (DRF
default) with one of these for role gating, rather than encoding role
logic inline in every view.
"""
from rest_framework.permissions import BasePermission, SAFE_METHODS


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_admin)


class IsInspector(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_inspector)


class IsReviewer(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_reviewer)


class IsAdminOrReviewer(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and (request.user.is_admin or request.user.is_reviewer)
        )

class IsAdminOrReviewerOrInspector(BasePermission):
    """Same as IsAdminOrReviewer, plus Inspectors — used where the officer
    who raised a finding also needs to be able to close it out themselves
    (e.g. small teams with no separate Admin/Reviewer on hand)."""

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_admin or request.user.is_reviewer or request.user.is_inspector)
        )


class IsAdminOrReadOnly(BasePermission):
    """Used for rule management: anyone authenticated can view rules,
    only Admins can create/edit/deactivate them."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.is_admin


class IsInspectorOrAdmin(BasePermission):
    """Inspection/product/scan creation: inspectors do the fieldwork,
    admins can also act on their behalf (e.g. data correction)."""

    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and (request.user.is_inspector or request.user.is_admin)
        )
