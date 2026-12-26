from rest_framework import serializers

from .models import Inspection
from accounts.serializers import UserSerializer


class InspectionSerializer(serializers.ModelSerializer):
    inspector_detail = UserSerializer(source="inspector", read_only=True)
    product_count = serializers.SerializerMethodField()

    class Meta:
        model = Inspection
        fields = [
            "id", "inspector", "inspector_detail", "date_time", "location", "latitude", "longitude",
            "market_name", "seller_name", "distributor_name", "status", "notes",
            "created_at", "updated_at", "product_count",
        ]
        read_only_fields = ["id", "inspector", "created_at", "updated_at"]

    def get_product_count(self, obj):
        return obj.products.count()


class InspectionCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Inspection
        fields = ["id", "date_time", "location", "latitude", "longitude", "market_name", "seller_name", "distributor_name", "notes"]
        read_only_fields = ["id"]
