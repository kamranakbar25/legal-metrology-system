from rest_framework import serializers

from .models import Violation, Evidence, Review


class EvidenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Evidence
        fields = ["id", "violation", "product_image", "cropped_image", "bbox", "ocr_text_snapshot", "confidence", "created_at"]


class ReviewSerializer(serializers.ModelSerializer):
    reviewer_username = serializers.CharField(source="reviewer.username", read_only=True)

    class Meta:
        model = Review
        fields = ["id", "violation", "reviewer", "reviewer_username", "decision", "remarks", "timestamp"]
        read_only_fields = ["id", "reviewer", "timestamp"]


class ReviewCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Review
        fields = ["violation", "decision", "remarks"]

    def validate_violation(self, value):
        if hasattr(value, "review"):
            raise serializers.ValidationError("This violation has already been reviewed. Use PATCH to update it.")
        return value


class ViolationSerializer(serializers.ModelSerializer):
    rule_id = serializers.CharField(source="compliance_check.rule.rule_id", read_only=True)
    rule_title = serializers.CharField(source="compliance_check.rule.title", read_only=True)
    legal_reference = serializers.CharField(source="compliance_check.rule.legal_reference", read_only=True)
    product_id = serializers.IntegerField(source="compliance_check.product_id", read_only=True)
    evidence_items = EvidenceSerializer(many=True, read_only=True)
    review = ReviewSerializer(read_only=True)

    class Meta:
        model = Violation
        fields = [
            "id", "compliance_check", "product_id", "field", "description", "severity", "confidence",
            "recommended_action", "human_review_status", "rule_id", "rule_title", "legal_reference",
            "evidence_items", "review", "created_at",
        ]
