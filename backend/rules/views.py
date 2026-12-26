"""
rules/views.py
------------------
Rule Management screen's API (Section 23: admin-only page). Anyone
authenticated can read the active rule set (useful for the frontend to
display "which rule triggered this" context); only Admins can create/
edit/deactivate rules — see IsAdminOrReadOnly.
"""
from rest_framework import viewsets, filters
from django_filters.rest_framework import DjangoFilterBackend

from accounts.permissions import IsAdminOrReadOnly
from .models import LegalRule
from .serializers import LegalRuleSerializer


class LegalRuleViewSet(viewsets.ModelViewSet):
    queryset = LegalRule.objects.all().order_by("rule_id")
    serializer_class = LegalRuleSerializer
    permission_classes = [IsAdminOrReadOnly]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ["category", "severity_default", "is_active"]
    search_fields = ["rule_id", "title", "legal_reference"]
