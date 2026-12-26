"""
products/views.py
--------------------
ProductViewSet — standard CRUD, scoped by inspection ownership same as
InspectionViewSet.
ProductImageUploadView — POST /api/products/{id}/images/ (multipart),
enforces file-type/size validation via the model's validators.
"""
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters

from accounts.permissions import IsInspectorOrAdmin
from .models import Product, ProductImage
from .serializers import ProductSerializer, ProductCreateSerializer, ProductImageUploadSerializer


class ProductViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ["category", "source", "is_imported", "inspection"]
    search_fields = ["name", "brand", "batch_number"]

    def get_queryset(self):
        user = self.request.user
        qs = Product.objects.select_related("inspection").prefetch_related("images").all()
        if user.is_inspector:
            return qs.filter(inspection__inspector=user)
        return qs

    def get_serializer_class(self):
        return ProductCreateSerializer if self.action == "create" else ProductSerializer

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsInspectorOrAdmin()]
        return [IsAuthenticated()]

    def perform_create(self, serializer):
        product = serializer.save()
        # First product logged under this inspection -> move it out of DRAFT.
        product.inspection.mark_in_progress()

    @action(detail=True, methods=["post"], parser_classes=[MultiPartParser, FormParser],
            permission_classes=[IsInspectorOrAdmin])
    def images(self, request, pk=None):
        """POST /api/products/{id}/images/ — attach one image to this product."""
        product = self.get_object()
        serializer = ProductImageUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        image = serializer.save(product=product)
        return Response(ProductImageUploadSerializer(image).data, status=status.HTTP_201_CREATED)