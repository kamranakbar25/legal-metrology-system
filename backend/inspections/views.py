"""
inspections/views.py
------------------------
Inspectors see/manage their own inspections; Admins and Reviewers see all
(Section 1: Reviewer can "Review inspection results", Admin can "View all
inspections"). Creation is restricted to Inspector/Admin.
"""
from rest_framework import viewsets, filters
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend

from accounts.permissions import IsInspectorOrAdmin
from .models import Inspection
from .serializers import InspectionSerializer, InspectionCreateSerializer


class InspectionViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["status", "inspector"]
    search_fields = ["market_name", "location", "seller_name"]
    ordering_fields = ["date_time", "created_at"]

    def get_queryset(self):
        user = self.request.user
        qs = Inspection.objects.select_related("inspector").all()
        if user.is_inspector:
            return qs.filter(inspector=user)
        return qs  # admins and reviewers see everything

    def get_serializer_class(self):
        return InspectionCreateSerializer if self.action == "create" else InspectionSerializer

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsInspectorOrAdmin()]
        return [IsAuthenticated()]

    def perform_create(self, serializer):
        serializer.save(inspector=self.request.user)
