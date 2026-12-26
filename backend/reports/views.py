"""
reports/views.py
--------------------
POST /api/reports/generate/  — {inspection_id, format} → generates PDF
                                 and/or DOCX, saves a Report row, returns it.
GET  /api/reports/{id}/      — retrieve a previously generated report's metadata/files.
GET  /api/reports/{id}/download/{fmt}/ — force-download the file (avoids
                                 popup-blocker/cross-origin issues with plain links).
"""
from django.core.files.base import ContentFile
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import AuditLog
from inspections.models import Inspection
from .models import Report
from .serializers import ReportSerializer, ReportGenerateSerializer
from .services import render_pdf, render_docx


class ReportGenerateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ReportGenerateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        inspection = get_object_or_404(Inspection, pk=serializer.validated_data["inspection_id"])
        fmt = serializer.validated_data["format"]

        report = Report.objects.create(inspection=inspection, generated_by=request.user)

        if fmt in ("pdf", "both"):
            pdf_bytes = render_pdf(inspection, request.user)
            report.pdf_file.save(f"inspection_{inspection.id}_report.pdf", ContentFile(pdf_bytes), save=False)
        if fmt in ("docx", "both"):
            docx_bytes = render_docx(inspection, request.user)
            report.docx_file.save(f"inspection_{inspection.id}_report.docx", ContentFile(docx_bytes), save=False)
        report.save()

        AuditLog.objects.create(
            actor=request.user, action=AuditLog.Action.REPORT_GENERATED,
            target_model="Inspection", target_id=str(inspection.id),
            meta={"report_id": report.id, "format": fmt},
            ip_address=getattr(request, "_audit_ip", None),
        )

        return Response(ReportSerializer(report).data, status=status.HTTP_201_CREATED)


class ReportDownloadView(APIView):
    """
    Serves a generated report file with Content-Disposition: attachment so
    the browser always downloads it directly — sidesteps cross-origin/
    popup-blocker quirks around the HTML <a download> attribute, which only
    works reliably for same-origin URLs.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, pk, fmt):
        report = get_object_or_404(Report, pk=pk)
        field = report.pdf_file if fmt == "pdf" else report.docx_file
        if not field:
            raise Http404(f"No {fmt} file exists for this report.")

        content_type = "application/pdf" if fmt == "pdf" else (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        response = FileResponse(
            field.open("rb"), as_attachment=True,
            filename=f"inspection_{report.inspection_id}_report.{fmt}",
            content_type=content_type,
        )
        return response


class ReportViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = Report.objects.select_related("inspection", "generated_by").all()
    serializer_class = ReportSerializer
    permission_classes = [IsAuthenticated]