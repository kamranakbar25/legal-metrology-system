"""
Central API router. Every endpoint listed in Section 22 of the master
spec is wired here, grouped by app.
"""
from django.http import JsonResponse
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from accounts.views import LoginView, LogoutView, MeView, UserViewSet
from inspections.views import InspectionViewSet
from products.views import ProductViewSet
from scanning.views import ScanTriggerView, ScanStatusView
from evidence.views import ViolationViewSet, ReviewViewSet
from rules.views import LegalRuleViewSet
from compliance.views import ExtractedDeclarationViewSet, ComplianceCheckViewSet
from dashboard.views import DashboardView
from reports.views import ReportGenerateView, ReportViewSet, ReportDownloadView


def health_check(request):
    return JsonResponse({"status": "ok", "service": "legal-metrology-compliance-api"})


router = DefaultRouter()
router.register("users", UserViewSet, basename="user")
router.register("inspections", InspectionViewSet, basename="inspection")
router.register("products", ProductViewSet, basename="product")
router.register("violations", ViolationViewSet, basename="violation")
router.register("reviews", ReviewViewSet, basename="review")
router.register("rules", LegalRuleViewSet, basename="legalrule")
router.register("declarations", ExtractedDeclarationViewSet, basename="declaration")
router.register("compliance-checks", ComplianceCheckViewSet, basename="compliancecheck")
router.register("reports", ReportViewSet, basename="report")

urlpatterns = [
    path("health/", health_check, name="health-check"),

    # Auth (Section 22)
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="auth-refresh"),
    path("auth/me/", MeView.as_view(), name="auth-me"),

    # Scanning
    path("scan/", ScanTriggerView.as_view(), name="scan-trigger"),
    path("scan/<int:pk>/", ScanStatusView.as_view(), name="scan-status"),

    # Dashboard
    path("dashboard/", DashboardView.as_view(), name="dashboard"),

    # Reports (generate is a custom action; retrieve/list via router above)
    path("reports/generate/", ReportGenerateView.as_view(), name="report-generate"),
    path("reports/<int:pk>/download/<str:fmt>/", ReportDownloadView.as_view(), name="report-download"),

    path("", include(router.urls)),
]
