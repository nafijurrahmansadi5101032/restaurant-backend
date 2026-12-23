import logging
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from django.conf import settings
from django.db import transaction
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from restaurant_core.models import (
    MenuItem,
    Order,
    OrderItem,
    Payment,
    RestaurantTable,
    User,
    Voucher,
)
from restaurant_core.serializers.order import OrderItemInputSerializer
from restaurant_core.services.bkash import (
    BkashAPIError,
    create_bkash_payment,
    execute_bkash_payment,
    get_bkash_token,
)

logger = logging.getLogger("bkash")


class RestaurantPaymentSettingsView(APIView):
    """
    Allows a RESTAURANT_ADMIN to view/update their own restaurant's
    bKash Merchant API credentials dynamically.
    Never exposes raw app_secret or password in GET responses.
    """
    permission_classes = [IsAuthenticated]

    def _is_restaurant_admin(self, user):
        return user.role == User.Role.RESTAURANT_ADMIN and bool(user.restaurant_id)

    def get(self, request):
        if not self._is_restaurant_admin(request.user):
            return Response(
                {"detail": "Only the Restaurant Admin can manage payment settings."},
                status=status.HTTP_403_FORBIDDEN,
            )

        restaurant = request.user.restaurant
        return Response({
            "bkash_enabled": restaurant.bkash_enabled,
            "bkash_is_sandbox": restaurant.bkash_is_sandbox,
            "bkash_app_key": restaurant.bkash_app_key,
            "bkash_username": restaurant.bkash_username,
            "has_app_secret": bool(restaurant.bkash_app_secret),
            "has_password": bool(restaurant.bkash_password),
            "is_bkash_ready": restaurant.is_bkash_ready,
        })

    def patch(self, request):
        if not self._is_restaurant_admin(request.user):
            return Response(
                {"detail": "Only the Restaurant Admin can manage payment settings."},
                status=status.HTTP_403_FORBIDDEN,
            )

        restaurant = request.user.restaurant
        data = request.data

        if "bkash_enabled" in data:
            restaurant.bkash_enabled = bool(data["bkash_enabled"])
        if "bkash_is_sandbox" in data:
            restaurant.bkash_is_sandbox = bool(data["bkash_is_sandbox"])
        if "bkash_app_key" in data:
            restaurant.bkash_app_key = str(data["bkash_app_key"]).strip()
        if "bkash_username" in data:
            restaurant.bkash_username = str(data["bkash_username"]).strip()

        # Only overwrite secret/password when a non-empty value is provided
        new_secret = str(data.get("bkash_app_secret") or "").strip()
        if new_secret:
            restaurant.bkash_app_secret = new_secret

        new_password = str(data.get("bkash_password") or "").strip()
        if new_password:
            restaurant.bkash_password = new_password

        if restaurant.bkash_enabled and not restaurant.has_bkash_credentials:
            return Response(
                {"detail": "Please provide all 4 bKash credentials before enabling bKash."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        restaurant.save(
            update_fields=[
                "bkash_enabled",
                "bkash_is_sandbox",
                "bkash_app_key",
                "bkash_app_secret",
                "bkash_username",
                "bkash_password",
            ]
        )

        return Response({
            "detail": "Payment settings updated successfully.",
            "bkash_enabled": restaurant.bkash_enabled,
            "bkash_is_sandbox": restaurant.bkash_is_sandbox,
            "bkash_app_key": restaurant.bkash_app_key,
            "bkash_username": restaurant.bkash_username,
            "has_app_secret": bool(restaurant.bkash_app_secret),
            "has_password": bool(restaurant.bkash_password),
            "is_bkash_ready": restaurant.is_bkash_ready,
        })


class BkashCreatePaymentView(APIView):
    """
    Creates an Order (PENDING_PAYMENT) + Payment (PENDING_ONLINE), initiates a
    tenant-specific bKash Tokenized Checkout session, and returns bkashURL.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        qr_slug = str(request.data.get("qr_slug") or "").strip()
        raw_items = request.data.get("items")
        raw_voucher_code = str(request.data.get("voucher_code") or "").strip().upper()

        if not qr_slug:
            return Response(
                {"detail": "qr_slug is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        items_serializer = OrderItemInputSerializer(data=raw_items, many=True)
        if not items_serializer.is_valid():
            return Response(
                {"items": items_serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        items_data = items_serializer.validated_data
        if not items_data:
            return Response(
                {"items": "At least one menu item is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        table = get_object_or_404(
            RestaurantTable.objects.select_related("restaurant"),
            static_qr_slug=qr_slug,
            restaurant__is_active=True,
        )
        restaurant = table.restaurant

        if not restaurant.is_bkash_ready:
            return Response(
                {"detail": "bKash payment is not enabled for this restaurant."},
                status=status.HTTP_400_BAD_REQUEST,
            )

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
            return Response(
                {"detail": "One or more selected items are unavailable or invalid."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        subtotal = Decimal("0.00")
        for item in items_data:
            subtotal += menu_items_map[item["menu_item_id"]].price * item["quantity"]

        discount_amount = Decimal("0.00")
        applied_voucher = None
        if raw_voucher_code:
            applied_voucher = Voucher.objects.filter(
                restaurant=restaurant,
                code=raw_voucher_code,
            ).first()
            if not applied_voucher or not applied_voucher.is_valid_now:
                return Response(
                    {"detail": "Invalid or expired voucher code."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if subtotal < applied_voucher.min_order_amount:
                return Response(
                    {
                        "detail": (
                            f"Minimum order amount of ৳ {applied_voucher.min_order_amount:.0f} "
                            "is required for this voucher."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            discount_amount = applied_voucher.calculate_discount(subtotal)

        total_amount = max(Decimal("0.00"), subtotal - discount_amount)
        if total_amount <= Decimal("0.00"):
            return Response(
                {"detail": "Online payment cannot be initiated for a 0 BDT order. Please place a cash order or adjust items."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            order = Order.objects.create(
                restaurant=restaurant,
                table=table,
                status=Order.Status.PENDING_PAYMENT,
                voucher_code=applied_voucher.code if applied_voucher else "",
                discount_amount=discount_amount,
            )
            OrderItem.objects.bulk_create([
                OrderItem(
                    order=order,
                    menu_item=menu_items_map[item["menu_item_id"]],
                    quantity=item["quantity"],
                    unit_price=menu_items_map[item["menu_item_id"]].price,
                    special_note=item.get("special_note", "").strip(),
                )
                for item in items_data
            ])
            payment = Payment.objects.create(
                order=order,
                total_amount=total_amount,
                paid_amount=Decimal("0.00"),
                payment_method=Payment.Method.BKASH,
                payment_status=Payment.PaymentStatus.PENDING_ONLINE,
            )

        merchant_invoice = f"ORD-{order.id}"
        callback_url = (
            f"{settings.BACKEND_BASE_URL}/api/public/payments/bkash/callback/"
            f"?order_id={order.id}"
        )

        logger.info(
            "Initiating bKash payment | order_id=%s restaurant_id=%s amount=%s",
            order.id,
            restaurant.id,
            total_amount,
        )

        try:
            id_token = get_bkash_token(restaurant)
            bkash_res = create_bkash_payment(
                restaurant=restaurant,
                id_token=id_token,
                amount=total_amount,
                merchant_invoice_number=merchant_invoice,
                callback_url=callback_url,
            )
        except (BkashAPIError, Exception):
            logger.exception("bKash create payment failed | order_id=%s", order.id)
            payment.payment_status = Payment.PaymentStatus.FAILED
            payment.save(update_fields=["payment_status"])
            order.status = Order.Status.CANCELLED
            order.save(update_fields=["status"])
            return Response(
                {"detail": "Could not connect to bKash. Please verify restaurant bKash credentials."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        if bkash_res.get("statusCode") == "0000" and bkash_res.get("bkashURL") and bkash_res.get("paymentID"):
            payment_id = bkash_res["paymentID"]
            payment.gateway_txn_id = payment_id
            payment.save(update_fields=["gateway_txn_id"])
            logger.info(
                "bKash payment created | order_id=%s paymentID=%s",
                order.id,
                payment_id,
            )
            return Response(
                {
                    "order_id": order.id,
                    "payment_id": payment_id,
                    "bkash_url": bkash_res["bkashURL"],
                },
                status=status.HTTP_200_OK,
            )

        logger.warning(
            "bKash create payment rejected | order_id=%s response=%s",
            order.id,
            bkash_res,
        )
        payment.payment_status = Payment.PaymentStatus.FAILED
        payment.save(update_fields=["payment_status"])
        order.status = Order.Status.CANCELLED
        order.save(update_fields=["status"])
        return Response(
            {"detail": bkash_res.get("statusMessage", "bKash payment initiation failed.")},
            status=status.HTTP_400_BAD_REQUEST,
        )


class BkashCallbackView(APIView):
    """
    Handles redirect callback from bKash using the order's restaurant credentials.
    """
    permission_classes = [AllowAny]

    def get(self, request):
        raw_order_id = request.GET.get("order_id", "")
        payment_id = (request.GET.get("paymentID") or "").strip()
        bkash_status = (request.GET.get("status") or "").strip()

        logger.info(
            "bKash callback received | order_id=%s paymentID=%s status=%s",
            raw_order_id,
            payment_id,
            bkash_status,
        )

        if not raw_order_id.isdigit():
            return Response(
                {"detail": "Invalid order_id."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        order_id = int(raw_order_id)

        with transaction.atomic():
            order = get_object_or_404(
                Order.objects.select_for_update()
                .select_related("table", "payment", "restaurant")
                .prefetch_related("items__menu_item"),
                id=order_id,
            )
            restaurant = order.restaurant
            payment = order.payment
            redirect_url = f"{settings.FRONTEND_BASE_URL}/menu/{order.table.static_qr_slug}/order/{order.id}"

            if (
                order.status != Order.Status.PENDING_PAYMENT
                or payment.payment_status != Payment.PaymentStatus.PENDING_ONLINE
            ):
                state = "success" if payment.payment_status == Payment.PaymentStatus.PAID else "failed"
                return redirect(f"{redirect_url}?payment={state}")

            if bkash_status != "success" or not payment_id:
                payment.payment_status = Payment.PaymentStatus.FAILED
                payment.save(update_fields=["payment_status"])
                order.status = Order.Status.CANCELLED
                order.save(update_fields=["status"])
                return redirect(f"{redirect_url}?payment=failed")

            if not payment.gateway_txn_id or payment_id != payment.gateway_txn_id:
                return redirect(f"{redirect_url}?payment=failed")

            try:
                id_token = get_bkash_token(restaurant)
                exec_res = execute_bkash_payment(restaurant, id_token, payment_id)
            except (BkashAPIError, Exception):
                logger.exception(
                    "bKash execute payment exception | order_id=%s paymentID=%s",
                    order.id,
                    payment_id,
                )
                payment.payment_status = Payment.PaymentStatus.FAILED
                payment.save(update_fields=["payment_status"])
                order.status = Order.Status.CANCELLED
                order.save(update_fields=["status"])
                return redirect(f"{redirect_url}?payment=failed")

            expected_invoice = f"ORD-{order.id}"
            try:
                paid_amt = Decimal(str(exec_res.get("amount", "0")))
            except (InvalidOperation, TypeError):
                paid_amt = Decimal("-1")

            is_valid_execution = (
                exec_res.get("statusCode") == "0000"
                and exec_res.get("transactionStatus") == "Completed"
                and exec_res.get("merchantInvoiceNumber") == expected_invoice
                and paid_amt == payment.total_amount
            )

            if is_valid_execution:
                trx_id = exec_res.get("trxID") or payment_id
                now = timezone.now()
                max_prep_mins = max(
                    (item.menu_item.prep_time_minutes for item in order.items.all()),
                    default=15,
                )

                payment.payment_status = Payment.PaymentStatus.PAID
                payment.paid_amount = payment.total_amount
                payment.gateway_txn_id = trx_id
                payment.paid_at = now
                payment.save(
                    update_fields=[
                        "payment_status",
                        "paid_amount",
                        "gateway_txn_id",
                        "paid_at",
                    ]
                )

                order.status = Order.Status.IN_PROCESS
                order.estimated_ready_at = now + timedelta(minutes=max_prep_mins)
                order.save(update_fields=["status", "estimated_ready_at"])

                if order.voucher_code:
                    Voucher.objects.filter(
                        restaurant=restaurant,
                        code=order.voucher_code,
                    ).filter(
                        Q(max_uses__isnull=True) | Q(used_count__lt=F("max_uses"))
                    ).update(used_count=F("used_count") + 1)

                order.table.live_status = RestaurantTable.LiveStatus.IN_PROCESS
                order.table.save(update_fields=["live_status", "status_updated_at"])

                return redirect(f"{redirect_url}?payment=success")

            payment.payment_status = Payment.PaymentStatus.FAILED
            payment.save(update_fields=["payment_status"])
            order.status = Order.Status.CANCELLED
            order.save(update_fields=["status"])
            return redirect(f"{redirect_url}?payment=failed")