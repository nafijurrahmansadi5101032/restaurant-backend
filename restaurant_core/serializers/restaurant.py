from rest_framework import serializers
from restaurant_core.models import Restaurant, RestaurantTable


class RestaurantBrandingSerializer(serializers.ModelSerializer):
    """
    Exposes restaurant branding (logo, banner, name), service mode,
    and whether bKash payment is enabled and configured.
    """
    is_bkash_ready = serializers.BooleanField(read_only=True)

    class Meta:
        model = Restaurant
        fields = [
            "id",
            "name",
            "logo",
            "banner",
            "address",
            "is_self_service",
            "is_bkash_ready",
        ]


class RestaurantTableSerializer(serializers.ModelSerializer):
    """
    Serializer for counter CCTV live table grid and table status updates.
    """
    live_status_display = serializers.CharField(
        source="get_live_status_display",
        read_only=True
    )

    class Meta:
        model = RestaurantTable
        fields = [
            "id",
            "table_number",
            "static_qr_slug",
            "live_status",
            "live_status_display",
            "status_updated_at",
        ]
        read_only_fields = ["id", "static_qr_slug", "status_updated_at"]