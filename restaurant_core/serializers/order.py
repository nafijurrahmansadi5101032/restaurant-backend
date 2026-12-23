from datetime import timedelta
from decimal import Decimal
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework import serializers
from restaurant_core.models import (
    MenuItem,
    Order,
    OrderItem,
    Payment,
    RestaurantTable,
    Voucher,
)


class OrderItemInputSerializer(serializers.Serializer):
    menu_item_id = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1)
    special_note = serializers.CharField(max_length=255, required=False, allow_blank=True)


class OrderItemDetailSerializer(serializers.ModelSerializer):
    menu_item_name = serializers.CharField(source="menu_item.name", read_only=True)
    subtotal = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = OrderItem
        fields = [
            "id",
            "menu_item",
            "menu_item_name",
            "quantity",
            "unit_price",
            "subtotal",
            "special_note",
        ]


class PaymentSerializer(serializers.ModelSerializer):
    net_revenue = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    handled_by_username = serializers.CharField(
        source="handled_by.username",
        read_only=True,
        default=None
    )

    class Meta:
        model = Payment
        fields = [
            "id",
            "total_amount",
            "paid_amount",
            "cash_refunded_amount",
            "net_revenue",
            "payment_method",
            "payment_status",
            "gateway_txn_id",
            "handled_by_username",
            "paid_at",
        ]


class OrderDetailSerializer(serializers.ModelSerializer):
    """
    Complete order representation for customer live tracking and counter dashboard.
    Computes dynamic customer display status including automatic 'Almost Ready' state
    when estimated preparation time expires.
    """
    items = OrderItemDetailSerializer(many=True, read_only=True)
    payment = PaymentSerializer(read_only=True)
    table_number = serializers.CharField(source="table.table_number", read_only=True)
    is_self_service = serializers.BooleanField(
        source="restaurant.is_self_service",
        read_only=True
    )
    customer_display_status = serializers.SerializerMethodField()
    remaining_seconds = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "order_token",
            "table",
            "table_number",
            "status",
            "customer_display_status",
            "is_self_service",
            "voucher_code",
            "discount_amount",
            "kot_printed",
            "estimated_ready_at",
            "remaining_seconds",
            "created_at",
            "items",
            "payment",
        ]

    def get_remaining_seconds(self, obj):
        if obj.status != Order.Status.IN_PROCESS or not obj.estimated_ready_at:
            return 0
        delta = (obj.estimated_ready_at - timezone.now()).total_seconds()
        return max(0, int(delta))

    def get_customer_display_status(self, obj):
        if obj.status == Order.Status.PENDING_PAYMENT:
            return "Awaiting Online Payment Confirmation"
        if obj.status == Order.Status.AWAITING_CASH:
            return "Awaiting Cash Payment at Counter"
        if obj.status == Order.Status.IN_PROCESS:
            if obj.estimated_ready_at and timezone.now() > obj.estimated_ready_at:
                return "Almost Ready — Adding Final Touches"
            return "In Process"
        if obj.status == Order.Status.READY_FOR_PICKUP:
            if obj.restaurant.is_self_service:
                return "Order Ready — Please Collect from Counter"
            # Waiter service keeps surprise delivery UX without alerting customer early
            return "In Process"
        if obj.status in [Order.Status.SERVED, Order.Status.ADJUSTED]:
            return "Served"
        if obj.status == Order.Status.CANCELLED:
            return "Cancelled"
        return obj.get_status_display()


class PublicOrderCreateSerializer(serializers.Serializer):
    """
    Handles guest CASH order submission from a table QR scan.
    Online payments (e.g. bKash) must go through server-verified gateway endpoints.
    """
    qr_slug = serializers.CharField(max_length=32)
    payment_method = serializers.ChoiceField(choices=Payment.Method.choices)
    voucher_code = serializers.CharField(max_length=40, required=False, allow_blank=True)
    items = OrderItemInputSerializer(many=True)

    def validate_items(self, value):
        if not value:
            raise serializers.ValidationError("At least one menu item is required.")
        return value

    def validate_payment_method(self, value):
        if value != Payment.Method.CASH:
            raise serializers.ValidationError(
                "Only CASH orders are accepted on this endpoint. "
                "Please use the online payment checkout endpoint for bKash/online payments."
            )
        return value

    def validate(self, attrs):
        qr_slug = attrs["qr_slug"]
        try:
            table = RestaurantTable.objects.select_related("restaurant").get(
                static_qr_slug=qr_slug,
                restaurant__is_active=True
            )
        except RestaurantTable.DoesNotExist:
            raise serializers.ValidationError({"qr_slug": "Invalid or inactive table QR code."})

        attrs["table"] = table
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        table = validated_data["table"]
        restaurant = table.restaurant
        raw_voucher_code = (validated_data.get("voucher_code") or "").strip().upper()
        items_data = validated_data["items"]

        item_ids = [item["menu_item_id"] for item in items_data]
        menu_items_map = {
            m.id: m
            for m in MenuItem.objects.filter(
                id__in=item_ids,
                restaurant=restaurant,
                is_available=True,
                is_deleted=False,
            )
        }

        if len(menu_items_map) != len(set(item_ids)):
            raise serializers.ValidationError(
                {"items": "One or more selected items are unavailable or invalid."}
            )

        subtotal = Decimal("0.00")
        for item in items_data:
            menu_obj = menu_items_map[item["menu_item_id"]]
            subtotal += menu_obj.price * item["quantity"]

        # Optional Voucher validation and discount calculation
        applied_voucher = None
        discount_amount = Decimal("0.00")
        if raw_voucher_code:
            applied_voucher = (
                Voucher.objects.select_for_update()
                .filter(restaurant=restaurant, code=raw_voucher_code)
                .first()
            )
            if not applied_voucher or not applied_voucher.is_valid_now:
                raise serializers.ValidationError(
                    {"voucher_code": "Invalid or expired voucher code."}
                )
            if subtotal < applied_voucher.min_order_amount:
                raise serializers.ValidationError(
                    {
                        "voucher_code": (
                            f"Minimum order amount of {applied_voucher.min_order_amount} BDT "
                            "is required for this voucher."
                        )
                    }
                )
            discount_amount = applied_voucher.calculate_discount(subtotal)

        total_amount = max(Decimal("0.00"), subtotal - discount_amount)

        order = Order.objects.create(
            restaurant=restaurant,
            table=table,
            status=Order.Status.AWAITING_CASH,
            voucher_code=applied_voucher.code if applied_voucher else "",
            discount_amount=discount_amount,
            estimated_ready_at=None,
        )

        order_items = [
            OrderItem(
                order=order,
                menu_item=menu_items_map[item["menu_item_id"]],
                quantity=item["quantity"],
                unit_price=menu_items_map[item["menu_item_id"]].price,
                special_note=item.get("special_note", ""),
            )
            for item in items_data
        ]
        OrderItem.objects.bulk_create(order_items)

        Payment.objects.create(
            order=order,
            total_amount=total_amount,
            paid_amount=Decimal("0.00"),
            payment_method=Payment.Method.CASH,
            payment_status=Payment.PaymentStatus.PENDING_CASH,
            gateway_txn_id=None,
            paid_at=None,
        )

        if applied_voucher:
            Voucher.objects.filter(pk=applied_voucher.pk).update(
                used_count=F("used_count") + 1
            )

        table.live_status = RestaurantTable.LiveStatus.CASH_REQUEST
        table.save(update_fields=["live_status", "status_updated_at"])

        return order


class OrderAdjustmentSerializer(serializers.Serializer):
    """
    Allows Cashier/Manager to replace order items after payment:
    - Downgrade (new total < paid_amount): records cash_refunded_amount returned from counter.
    - Upgrade (new total > paid_amount): records extra cash collected at counter.
    """
    items = OrderItemInputSerializer(many=True)

    def validate_items(self, value):
        if not value:
            raise serializers.ValidationError("Adjusted order must contain at least one item.")
        return value