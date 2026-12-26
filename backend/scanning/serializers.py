from rest_framework import serializers
from .models import Scan


class ScanSerializer(serializers.ModelSerializer):
    stage_display = serializers.CharField(source="get_stage_display", read_only=True)

    class Meta:
        model = Scan
        fields = [
            "id", "product", "triggered_by", "stage", "stage_display", "progress_pct",
            "error_message", "started_at", "finished_at",
        ]
        read_only_fields = ["id", "triggered_by", "stage", "progress_pct", "error_message", "started_at", "finished_at"]


class ScanTriggerSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
