from rest_framework import serializers

from .models import Product, ProductImage


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = [
            "id", "product", "image_type", "original_file", "processed_file",
            "width_px", "height_px", "reference_object_width_mm", "reference_object_width_px",
            "uploaded_at",
        ]
        read_only_fields = ["id", "processed_file", "width_px", "height_px", "uploaded_at"]


class ProductImageUploadSerializer(serializers.ModelSerializer):
    """Used by POST /api/products/{id}/images/ — product is set from the URL, not the body."""

    class Meta:
        model = ProductImage
        fields = ["id", "image_type", "original_file", "reference_object_width_mm", "reference_object_width_px"]
        read_only_fields = ["id"]


class ProductSerializer(serializers.ModelSerializer):
    images = ProductImageSerializer(many=True, read_only=True)
    latest_compliance_status = serializers.SerializerMethodField()
    latest_compliance_score = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id", "inspection", "name", "brand", "category", "batch_number", "source", "is_imported",
            "ecommerce_has_country_filter", "created_at", "updated_at", "images",
            "latest_compliance_status", "latest_compliance_score",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_latest_compliance_status(self, obj):
        from rules.scoring import compute_compliance_score
        from evidence.models import Violation

        violations = list(Violation.objects.filter(compliance_check__product=obj))
        if not obj.compliance_checks.exists():
            return None
        return compute_compliance_score(violations).status

    def get_latest_compliance_score(self, obj):
        from rules.scoring import compute_compliance_score
        from evidence.models import Violation

        violations = list(Violation.objects.filter(compliance_check__product=obj))
        if not obj.compliance_checks.exists():
            return None
        return compute_compliance_score(violations).score


class ProductCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["id", "inspection", "name", "brand", "category", "batch_number", "source", "is_imported", "ecommerce_has_country_filter"]
        read_only_fields = ["id"]
