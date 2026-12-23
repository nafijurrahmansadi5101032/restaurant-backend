from datetime import datetime
from decimal import Decimal
from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from restaurant_core.models import OrderItem, Payment
from restaurant_core.permissions import HasTenantPermission


class SalesAnalyticsDashboardView(APIView):
    """
    Live & historical single-day sales overview for staff with 'can_view_analytics'.
    Supports '?date=YYYY-MM-DD' query parameter (defaults to today in Asia/Dhaka timezone).
    """
    permission_classes = [HasTenantPermission("can_view_analytics")]

    def get(self, request):
        date_str = request.query_params.get("date")
        if date_str:
            try:
                target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            except ValueError:
                return Response(
                    {"detail": "Invalid date format. Use YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            target_date = timezone.localdate()

        payments_qs = Payment.objects.filter(
            order__restaurant=request.user.restaurant,
            payment_status__in=[
                Payment.PaymentStatus.PAID,
                Payment.PaymentStatus.PARTIALLY_REFUNDED,
            ],
            paid_at__date=target_date,
        )

        aggregates = payments_qs.aggregate(
            total_collected=Sum("paid_amount"),
            total_refunded=Sum("cash_refunded_amount"),
        )
        total_collected = aggregates["total_collected"] or Decimal("0.00")
        total_refunded = aggregates["total_refunded"] or Decimal("0.00")
        net_sales_revenue = total_collected - total_refunded
        total_orders = payments_qs.count()

        # Cash vs Online payment breakdown
        cash_qs = payments_qs.filter(payment_method=Payment.Method.CASH)
        cash_agg = cash_qs.aggregate(
            collected=Sum("paid_amount"),
            refunded=Sum("cash_refunded_amount"),
        )
        cash_collected = cash_agg["collected"] or Decimal("0.00")
        cash_refunded = cash_agg["refunded"] or Decimal("0.00")

        online_qs = payments_qs.exclude(payment_method=Payment.Method.CASH)
        online_agg = online_qs.aggregate(
            collected=Sum("paid_amount"),
            refunded=Sum("cash_refunded_amount"),
        )
        online_collected = online_agg["collected"] or Decimal("0.00")
        online_refunded = online_agg["refunded"] or Decimal("0.00")

        line_total_expr = ExpressionWrapper(
            F("quantity") * F("unit_price"),
            output_field=DecimalField(max_digits=12, decimal_places=2),
        )

        item_breakdown_qs = (
            OrderItem.objects.filter(order__payment__in=payments_qs)
            .values("menu_item_id", "menu_item__name")
            .annotate(
                total_quantity_sold=Sum("quantity"),
                total_item_revenue=Sum(line_total_expr),
            )
            .order_by("-total_quantity_sold", "-total_item_revenue")
        )

        items_list = [
            {
                "menu_item_id": row["menu_item_id"],
                "name": row["menu_item__name"],
                "quantity_sold": row["total_quantity_sold"],
                "revenue": str(row["total_item_revenue"] or Decimal("0.00")),
            }
            for row in item_breakdown_qs
        ]

        total_items_sold = sum(item["quantity_sold"] for item in items_list)
        top_selling_item = items_list[0] if items_list else None

        return Response({
            "date": str(target_date),
            "summary": {
                "net_sales_revenue": str(net_sales_revenue),
                "total_collected": str(total_collected),
                "total_cash_refunded": str(total_refunded),
                "total_orders": total_orders,
                "total_items_sold": total_items_sold,
            },
            "payment_breakdown": {
                "cash": {
                    "orders_count": cash_qs.count(),
                    "total_collected": str(cash_collected),
                    "total_cash_refunded": str(cash_refunded),
                    "net_revenue": str(cash_collected - cash_refunded),
                },
                "online": {
                    "orders_count": online_qs.count(),
                    "total_collected": str(online_collected),
                    "total_cash_refunded": str(online_refunded),
                    "net_revenue": str(online_collected - online_refunded),
                },
            },
            "top_selling_item": top_selling_item,
            "item_breakdown": items_list,
        })