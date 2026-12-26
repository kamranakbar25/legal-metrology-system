from rest_framework import serializers

from .models import ExtractedDeclaration, ComplianceCheck


class ExtractedDeclarationSerializer(serializers.ModelSerializer):
    field_name_display = serializers.CharField(source="get_field_name_display", read_only=True)

    class Meta:
        model = ExtractedDeclaration
        fields = [
            "id", "product", "field_name", "field_name_display", "value_raw", "value_normalized",
            "normalized_json", "source_ocr_result", "confidence", "extraction_method",
            "is_manually_edited", "edited_by", "created_at",
        ]
        read_only_fields = ["id", "created_at", "source_ocr_result", "confidence", "extraction_method"]


class ExtractedDeclarationEditSerializer(serializers.ModelSerializer):
    """Human-in-the-loop correction path (Section 17): officer overrides an
    extracted value; is_manually_edited/edited_by are set server-side."""

    class Meta:
        model = ExtractedDeclaration
        fields = ["value_normalized"]

    def update(self, instance, validated_data):
        instance.value_normalized = validated_data["value_normalized"]
        instance.is_manually_edited = True
        instance.edited_by = self.context["request"].user
        instance.save(update_fields=["value_normalized", "is_manually_edited", "edited_by"])
        return instance


class ComplianceCheckSerializer(serializers.ModelSerializer):
    rule_id = serializers.CharField(source="rule.rule_id", read_only=True)
    rule_title = serializers.CharField(source="rule.title", read_only=True)
    legal_reference = serializers.CharField(source="rule.legal_reference", read_only=True)

    class Meta:
        model = ComplianceCheck
        fields = ["id", "product", "rule", "rule_id", "rule_title", "legal_reference", "status", "confidence", "message", "checked_at"]
