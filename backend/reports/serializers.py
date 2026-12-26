from rest_framework import serializers
from .models import Report


class ReportSerializer(serializers.ModelSerializer):
    generated_by_username = serializers.CharField(source="generated_by.username", read_only=True)

    class Meta:
        model = Report
        fields = ["id", "inspection", "generated_by", "generated_by_username", "pdf_file", "docx_file", "generated_at"]
        read_only_fields = ["id", "generated_by", "pdf_file", "docx_file", "generated_at"]


class ReportGenerateSerializer(serializers.Serializer):
    inspection_id = serializers.IntegerField()
    format = serializers.ChoiceField(choices=["pdf", "docx", "both"], default="pdf")
