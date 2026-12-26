from rest_framework import serializers
from .models import OCRResult


class OCRResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = OCRResult
        fields = ["id", "product_image", "engine", "language", "text", "confidence", "bbox", "created_at"]
