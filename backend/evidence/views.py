"""
evidence/views.py
--------------------
ViolationViewSet — read-only (findings are engine-generated, not
directly editable; the way to act on one is via ReviewViewSet).
ReviewViewSet — POST creates a review decision (Section 17: accept/
reject/modify/mark false positive), PATCH updates it. Both update
Violation.human_review_status and write an AuditLog entry.
"""
from rest_framework import viewsets, mixins, filters
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend

from accounts.permissions import IsAdminOrReviewer
from accounts.models import AuditLog
from .models import Violation, Review
from .serializers import ViolationSerializer, ReviewSerializer, ReviewCreateSerializer
from accounts.permissions import IsAdminOrReviewerOrInspector



class ReviewViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminOrReviewerOrInspector]


class ViolationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = ViolationSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["severity", "human_review_status", "confidence"]
    ordering_fields = ["created_at", "severity"]

    def get_queryset(self):
        user = self.request.user
        qs = Violation.objects.select_related(
            "compliance_check__rule", "compliance_check__product"
        ).prefetch_related("evidence_items", "review").all()
        if user.is_inspector:
            qs = qs.filter(compliance_check__product__inspection__inspector=user)

        product_id = self.request.query_params.get("product")
        if product_id:
            qs = qs.filter(compliance_check__product_id=product_id)
        inspection_id = self.request.query_params.get("inspection")
        if inspection_id:
            qs = qs.filter(compliance_check__product__inspection_id=inspection_id)

        return qs


class ReviewViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminOrReviewer]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return Review.objects.select_related("violation", "reviewer").all()

    def get_serializer_class(self):
        return ReviewCreateSerializer if self.action in ("create", "partial_update") else ReviewSerializer

    def perform_create(self, serializer):
        review = serializer.save(reviewer=self.request.user)
        violation = review.violation
        violation.human_review_status = review.decision
        violation.save(update_fields=["human_review_status"])
        AuditLog.objects.create(
            actor=self.request.user, action=AuditLog.Action.REVIEW,
            target_model="Violation", target_id=str(violation.id),
            meta={"decision": review.decision, "remarks": review.remarks},
            ip_address=getattr(self.request, "_audit_ip", None),
        )
        violation.compliance_check.product.inspection.refresh_completion_status()

    def perform_update(self, serializer):
        review = serializer.save()
        violation = review.violation
        violation.human_review_status = review.decision
        violation.save(update_fields=["human_review_status"])
        AuditLog.objects.create(
            actor=self.request.user, action=AuditLog.Action.REVIEW,
            target_model="Violation", target_id=str(violation.id),
            meta={"decision": review.decision, "remarks": review.remarks, "updated": True},
            ip_address=getattr(self.request, "_audit_ip", None),
        )
        violation.compliance_check.product.inspection.refresh_completion_status()