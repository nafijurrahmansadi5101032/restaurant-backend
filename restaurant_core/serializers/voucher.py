from decimal import Decimal
from rest_framework import serializers
from restaurant_core.models import Voucher


class VoucherSerializer(serializers.ModelSerializer):
    is_valid_now = serializers.BooleanField(read_only=True)

    class Meta:
        model = Voucher
        fields = [
            "id",
            "code",
            "discount_type",
            "discount_value",
            "min_order_amount",
            "max_uses",
            "used_count",
            "expires_at",
            "is_active",
            "is_valid_now",
            "created_at",
        ]
        read_only_fields = ["id", "used_count", "is_valid_now", "created_at"]

    def validate_code(self, value):
        cleaned = value.strip().upper()
        if not cleaned:
            raise serializers.ValidationError("Voucher code cannot be empty.")
        return cleaned

    def validate_discount_value(self, value):
        if value <= Decimal("0.00"):
            raise serializers.ValidationError("Discount value must be greater than zero.")
        return value

    def validate(self, attrs):
        discount_type = attrs.get(
            "discount_type",
            self.instance.discount_type if self.instance else Voucher.DiscountType.FIXED,
        )
        discount_value = attrs.get(
            "discount_value",
            self.instance.discount_value if self.instance else Decimal("0.00"),
        )
        if discount_type == Voucher.DiscountType.PERCENT and discount_value > Decimal("100.00"):
            raise serializers.ValidationError(
                {"discount_value": "Percentage discount cannot exceed 100%."}
            )
        return attrs


class PublicVoucherValidateSerializer(serializers.Serializer):
    qr_slug = serializers.CharField(max_length=32)
    code = serializers.CharField(max_length=40)
    subtotal = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.00"))