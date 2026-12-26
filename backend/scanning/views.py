"""
scanning/views.py
---------------------
POST /api/scan/       — {product_id} → creates a Scan row, runs the
                         pipeline (sync by default per SCAN_RUN_SYNC —
                         see config/settings.py — or async via Celery),
                         returns the Scan.
GET  /api/scan/{id}/  — poll target for the frontend's progress stepper.
"""
from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsInspectorOrAdmin
from accounts.models import AuditLog
from products.models import Product
from .models import Scan
from .serializers import ScanSerializer, ScanTriggerSerializer
from .tasks import run_scan_pipeline, run_scan_pipeline_task


class ScanTriggerView(APIView):
    permission_classes = [IsInspectorOrAdmin]

    def post(self, request):
        serializer = ScanTriggerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = get_object_or_404(Product, pk=serializer.validated_data["product_id"])

        scan = Scan.objects.create(product=product, triggered_by=request.user, stage=Scan.Stage.QUEUED)
        product.inspection.mark_in_progress()

        AuditLog.objects.create(
            actor=request.user, action=AuditLog.Action.SCAN,
            target_model="Product", target_id=str(product.id),
            meta={"scan_id": scan.id},
            ip_address=getattr(request, "_audit_ip", None),
        )

        if settings.SCAN_RUN_SYNC:
            scan = run_scan_pipeline(scan.id)
        else:
            run_scan_pipeline_task.delay(scan.id)

        return Response(ScanSerializer(scan).data, status=status.HTTP_201_CREATED)


class ScanStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        scan = get_object_or_404(Scan, pk=pk)
        return Response(ScanSerializer(scan).data)