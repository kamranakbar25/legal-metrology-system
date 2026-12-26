"""
dashboard/views.py
----------------------
GET /api/dashboard/ — the metrics behind the Dashboard screen (Section 19).
Pure aggregation over models owned by other apps — this app intentionally
holds no models of its own (see dashboard/models.py's comment).
"""
from datetime import timedelta

from django.db.models import Count
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from inspections.models import Inspection
from products.models import Product
from evidence.models import Violation
from rules.scoring import compute_compliance_score


class DashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        inspections = Inspection.objects.all()
        products = Product.objects.all()
        violations = Violation.objects.select_related("compliance_check__product")

        if user.is_inspector:
            inspections = inspections.filter(inspector=user)
            products = products.filter(inspection__inspector=user)
            violations = violations.filter(compliance_check__product__inspection__inspector=user)

        # Compliance status per product (derived, same logic as ProductSerializer)
        compliant, non_compliant, review_required = 0, 0, 0
        for product in products.prefetch_related("compliance_checks"):
            if not product.compliance_checks.exists():
                continue
            product_violations = [v for v in violations if v.compliance_check.product_id == product.id]
            status = compute_compliance_score(product_violations).status
            if status == "COMPLIANT":
                compliant += 1
            elif status == "NON_COMPLIANT":
                non_compliant += 1
            else:
                review_required += 1

        high_severity_count = violations.filter(severity__in=["CRITICAL", "HIGH"]).count()

        common_violations = (
            violations.values("field").annotate(count=Count("id")).order_by("-count")[:5]
        )

        recent_inspections = inspections.order_by("-date_time")[:5]

        thirty_days_ago = timezone.now() - timedelta(days=30)
        monthly_trend = (
            inspections.filter(date_time__gte=thirty_days_ago)
            .extra(select={"day": "date(date_time)"})
            .values("day")
            .annotate(count=Count("id"))
            .order_by("day")
        )

        return Response({
            "total_inspections": inspections.count(),
            "products_scanned": products.count(),
            "compliant_products": compliant,
            "non_compliant_products": non_compliant,
            "review_required_products": review_required,
            "high_severity_violations": high_severity_count,
            "most_common_violations": list(common_violations),
            "recent_inspections": [
                {
                    "id": i.id, "market_name": i.market_name, "location": i.location,
                    "date_time": i.date_time, "status": i.status,
                }
                for i in recent_inspections
            ],
            "monthly_trend": list(monthly_trend),
        })
