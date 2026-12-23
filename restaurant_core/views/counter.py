from datetime import timedelta
from decimal import Decimal
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from restaurant_core.models import (
    MenuItem,
    Order,
    OrderItem,
    Payment,
    RestaurantTable,
)
from restaurant_core.permissions import (
    HasTenantPermission,
    IsCounterStaffOrAdmin,
    IsSameRestaurantObject,
)
from restaurant_core.serializers import (
    OrderAdjustmentSerializer,
    OrderDetailSerializer,
    RestaurantTableSerializer,
)


class CounterTableGridView(APIView):
    """
    Live CCTV table overview showing all 6 table states for counter staff.
    """
    permission_classes = [IsCounterStaffOrAdmin]

    def get(self, request):
        tables = RestaurantTable.objects.filter(restaurant=request.user.restaurant)
        return Response(RestaurantTableSerializer(tables, many=True).data)


class CounterUpdateTableStatusView(APIView):
    """
    Allows counter staff to mark a table as AVAILABLE after cleaning
    or manually override live table status.
    """
    permission_classes = [IsCounterStaffOrAdmin, IsSameRestaurantObject]

    def patch(self, request, table_id):
        table = get_object_or_404(
            RestaurantTable,
            id=table_id,
            restaurant=request.user.restaurant,
        )
        self.check_object_permissions(request, table)

        new_status = request.data.get("live_status")
        if new_status not in RestaurantTable.LiveStatus.values:
            return Response(
                {"detail": "Invalid table live status."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        table.live_status = new_status
        table.save(update_fields=["live_status", "status_updated_at"])
        return Response(RestaurantTableSerializer(table).data)


class CounterOrderListView(APIView):
    """
    Lists orders for the counter dashboard, optionally filtered by status.
    Excludes abandoned PENDING_PAYMENT and CANCELLED orders from the default queue.
    """
    permission_classes = [IsCounterStaffOrAdmin]

    def get(self, request):
        queryset = (
            Order.objects.select_related("restaurant", "table", "payment")
            .prefetch_related("items__menu_item")
            .filter(restaurant=request.user.restaurant)
        )

        status_param = request.query_params.get("status")
        if status_param:
            queryset = queryset.filter(status=status_param)
        else:
            queryset = queryset.exclude(
                status__in=[
                    Order.Status.PENDING_PAYMENT,
                    Order.Status.CANCELLED,
                ]
            )

        return Response(OrderDetailSerializer(queryset[:100], many=True).data)


class ConfirmCashPaymentView(APIView):
    """
    Confirms cash received at counter for AWAITING_CASH orders, starts the
    kitchen ETA countdown, and sets the table status to IN_PROCESS.
    """
    permission_classes = [IsCounterStaffOrAdmin, IsSameRestaurantObject]

    @transaction.atomic
    def post(self, request, order_id):
        order = get_object_or_404(
            Order.objects.select_related("table", "payment").prefetch_related(
                "items__menu_item"
            ),
            id=order_id,
            restaurant=request.user.restaurant,
        )
        self.check_object_permissions(request, order)

        if order.status != Order.Status.AWAITING_CASH:
            return Response(
                {"detail": "Order is not awaiting cash confirmation."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        now = timezone.now()
        max_prep_mins = max(
            (item.menu_item.prep_time_minutes for item in order.items.all()),
            default=15,
        )

        order.status = Order.Status.IN_PROCESS
        order.estimated_ready_at = now + timedelta(minutes=max_prep_mins)
        order.save(update_fields=["status", "estimated_ready_at"])

        payment = order.payment
        payment.paid_amount = payment.total_amount
        payment.payment_status = Payment.PaymentStatus.PAID
        payment.handled_by = request.user
        payment.paid_at = now
        payment.save(
            update_fields=["paid_amount", "payment_status", "handled_by", "paid_at"]
        )

        table = order.table
        table.live_status = RestaurantTable.LiveStatus.IN_PROCESS
        table.save(update_fields=["live_status", "status_updated_at"])

        return Response(OrderDetailSerializer(order).data)


class MarkKotPrintedView(APIView):
    """
    Marks that the physical paper KOT slip has been printed at the counter.
    """
    permission_classes = [IsCounterStaffOrAdmin, IsSameRestaurantObject]

    def post(self, request, order_id):
        order = get_object_or_404(
            Order,
            id=order_id,
            restaurant=request.user.restaurant,
        )
        self.check_object_permissions(request, order)

        order.kot_printed = True
        order.save(update_fields=["kot_printed"])
        return Response(
            {"id": order.id, "order_token": order.order_token, "kot_printed": True}
        )


class CallOrderPickupView(APIView):
    """
    Marks order as READY_FOR_PICKUP and updates pickup_called_at timestamp
    so the customer's browser triggers vibration, sound, and notification.
    Can be clicked multiple times to send a reminder ping.
    """
    permission_classes = [IsCounterStaffOrAdmin, IsSameRestaurantObject]

    @transaction.atomic
    def post(self, request, order_id):
        order = get_object_or_404(
            Order.objects.select_related("restaurant", "table", "payment")
            .prefetch_related("items__menu_item"),
            id=order_id,
            restaurant=request.user.restaurant,
        )
        self.check_object_permissions(request, order)

        if order.status not in [
            Order.Status.IN_PROCESS,
            Order.Status.READY_FOR_PICKUP,
            Order.Status.ADJUSTED,
        ]:
            return Response(
                {"detail": "Order cannot be called for pickup from its current state."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        order.status = Order.Status.READY_FOR_PICKUP
        order.pickup_called_at = timezone.now()
        order.save(update_fields=["status", "pickup_called_at"])

        return Response(OrderDetailSerializer(order).data)


class MarkOrderServedView(APIView):
    """
    Marks order as SERVED and updates table status to SERVED.
    """
    permission_classes = [IsCounterStaffOrAdmin, IsSameRestaurantObject]

    @transaction.atomic
    def post(self, request, order_id):
        order = get_object_or_404(
            Order.objects.select_related("restaurant", "table", "payment")
            .prefetch_related("items__menu_item"),
            id=order_id,
            restaurant=request.user.restaurant,
        )
        self.check_object_permissions(request, order)

        if order.status not in [
            Order.Status.IN_PROCESS,
            Order.Status.READY_FOR_PICKUP,
            Order.Status.ADJUSTED,
        ]:
            return Response(
                {"detail": "Order cannot be marked as served from its current state."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        order.status = Order.Status.SERVED
        order.save(update_fields=["status"])

        table = order.table
        table.live_status = RestaurantTable.LiveStatus.SERVED
        table.save(update_fields=["live_status", "status_updated_at"])

        return Response(OrderDetailSerializer(order).data)


class AdjustOrderAndRefundView(APIView):
    """
    Replaces items on a paid order when an item runs out or customer swaps dishes.
    - If items list is empty (all quantities set to 0): issues a full refund and cancels the order.
    - Preserves original voucher discount_amount when calculating new_total.
    - If new total < already paid amount: records cash_refunded_amount returned from counter.
    - If new total > already paid amount: adds extra payment collected at counter.
    - Keeps IN_PROCESS / READY_FOR_PICKUP status intact so remaining items stay in the active queue.
    """
    permission_classes = [
        HasTenantPermission("can_refund_cash"),
        IsSameRestaurantObject,
    ]

    @transaction.atomic
    def post(self, request, order_id):
        order = get_object_or_404(
            Order.objects.select_for_update()
            .select_related("restaurant", "table", "payment"),
            id=order_id,
            restaurant=request.user.restaurant,
        )
        self.check_object_permissions(request, order)

        payment = order.payment
        if (
            order.status == Order.Status.CANCELLED
            or payment.payment_status
            not in [
                Payment.PaymentStatus.PAID,
                Payment.PaymentStatus.PARTIALLY_REFUNDED,
            ]
        ):
            return Response(
                {
                    "detail": (
                        "Only paid and non-cancelled orders can be adjusted."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        raw_items = request.data.get("items", [])

        # Handle full refund when all item quantities are reduced to 0
        if isinstance(raw_items, list) and len(raw_items) == 0:
            already_net_paid = max(
                Decimal("0.00"),
                payment.paid_amount - payment.cash_refunded_amount,
            )
            order.items.all().delete()

            payment.cash_refunded_amount += already_net_paid
            payment.total_amount = Decimal("0.00")
            payment.payment_status = (
                Payment.PaymentStatus.REFUNDED
                if hasattr(Payment.PaymentStatus, "REFUNDED")
                else Payment.PaymentStatus.PARTIALLY_REFUNDED
            )
            payment.handled_by = request.user
            payment.save(
                update_fields=[
                    "total_amount",
                    "cash_refunded_amount",
                    "payment_status",
                    "handled_by",
                ]
            )

            order.status = Order.Status.CANCELLED
            order.save(update_fields=["status"])

            data = OrderDetailSerializer(order).data
            data["adjustment_summary"] = {
                "cash_returned_to_customer": str(already_net_paid),
                "extra_cash_collected": "0.00",
                "full_refund": True,
            }
            return Response(data)

        serializer = OrderAdjustmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        items_data = serializer.validated_data["items"]

        item_ids = [item["menu_item_id"] for item in items_data]
        menu_items_map = {
            m.id: m
            for m in MenuItem.objects.filter(
                id__in=item_ids,
                restaurant=order.restaurant,
                is_available=True,
                is_deleted=False,
            )
        }
        if len(menu_items_map) != len(set(item_ids)):
            return Response(
                {"detail": "One or more replacement items are unavailable or invalid."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        order.items.all().delete()
        new_subtotal = Decimal("0.00")
        new_items = []
        for item in items_data:
            menu_obj = menu_items_map[item["menu_item_id"]]
            qty = item["quantity"]
            new_subtotal += menu_obj.price * qty
            new_items.append(
                OrderItem(
                    order=order,
                    menu_item=menu_obj,
                    quantity=qty,
                    unit_price=menu_obj.price,
                    special_note=item.get("special_note", ""),
                )
            )
        OrderItem.objects.bulk_create(new_items)

        # Account for any discount_amount already applied via voucher
        new_total = max(Decimal("0.00"), new_subtotal - order.discount_amount)

        already_net_paid = payment.paid_amount - payment.cash_refunded_amount
        cash_to_return = Decimal("0.00")
        extra_cash_to_collect = Decimal("0.00")

        if new_total < already_net_paid:
            cash_to_return = already_net_paid - new_total
            payment.cash_refunded_amount += cash_to_return
            payment.payment_status = Payment.PaymentStatus.PARTIALLY_REFUNDED
        elif new_total > already_net_paid:
            extra_cash_to_collect = new_total - already_net_paid
            payment.paid_amount += extra_cash_to_collect

        payment.total_amount = new_total
        payment.handled_by = request.user
        payment.save(
            update_fields=[
                "total_amount",
                "paid_amount",
                "cash_refunded_amount",
                "payment_status",
                "handled_by",
            ]
        )

        # Keep active cooking/ready status so remaining items stay in the queue
        if order.status not in [
            Order.Status.IN_PROCESS,
            Order.Status.READY_FOR_PICKUP,
        ]:
            order.status = Order.Status.ADJUSTED
            order.save(update_fields=["status"])

        data = OrderDetailSerializer(order).data
        data["adjustment_summary"] = {
            "cash_returned_to_customer": str(cash_to_return),
            "extra_cash_collected": str(extra_cash_to_collect),
            "full_refund": False,
        }
        return Response(data)