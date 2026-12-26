from rest_framework import serializers
from .models import LegalRule


class LegalRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = LegalRule
        fields = [
            "id", "rule_id", "code_ref", "title", "category", "severity_default",
            "legal_text_summary", "legal_reference", "notification_number", "effective_date",
            "superseded_by", "condition_spec", "is_active", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
