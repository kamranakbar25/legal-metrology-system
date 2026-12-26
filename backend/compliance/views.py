"""
compliance/views.py
-----------------------
Read access to extracted declarations/compliance checks, plus the
manual-correction path for declarations (Section 17: "Modify extracted
field").
"""
from rest_framework import viewsets, mixins
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend

from accounts.permissions import IsInspectorOrAdmin
from .models import ExtractedDeclaration, ComplianceCheck
from .serializers import (
    ExtractedDeclarationSerializer, ExtractedDeclarationEditSerializer, ComplianceCheckSerializer,
)


class ExtractedDeclarationViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet
):
    queryset = ExtractedDeclaration.objects.select_related("product", "source_ocr_result").all()
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["product", "field_name", "is_manually_edited"]

    def get_serializer_class(self):
        return ExtractedDeclarationEditSerializer if self.action in ("update", "partial_update") else ExtractedDeclarationSerializer

    def get_permissions(self):
        if self.action in ("update", "partial_update"):
            return [IsInspectorOrAdmin()]
        return [IsAuthenticated()]


class ComplianceCheckViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = ComplianceCheck.objects.select_related("rule", "product").all()
    serializer_class = ComplianceCheckSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["product", "status", "rule"]
