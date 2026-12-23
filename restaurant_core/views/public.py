from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from restaurant_core.models import Category, MenuItem, Order, RestaurantTable
from restaurant_core.serializers import (
    CategoryWithItemsSerializer,
    OrderDetailSerializer,
    PublicOrderCreateSerializer,
    RestaurantBrandingSerializer,
)


class PublicTableMenuView(APIView):
    """
    Guest endpoint triggered on table QR scan.
    Returns restaurant branding, table info, and active (non-deleted) categories & items.
    """
    permission_classes = [AllowAny]

    def get(self, request, qr_slug):
        table = get_object_or_404(
            RestaurantTable.objects.select_related("restaurant"),
            static_qr_slug=qr_slug,
            restaurant__is_active=True,
        )

        if table.live_status in [
            RestaurantTable.LiveStatus.AVAILABLE,
            RestaurantTable.LiveStatus.NEEDS_CLEANING,
        ]:
            table.live_status = RestaurantTable.LiveStatus.BROWSING
            table.save(update_fields=["live_status", "status_updated_at"])

        active_items_qs = MenuItem.objects.filter(is_deleted=False).order_by(
            "display_order", "id"
        )
        categories = (
            Category.objects.filter(
                restaurant=table.restaurant,
                is_deleted=False,
            )
            .prefetch_related(Prefetch("items", queryset=active_items_qs))
            .order_by("display_order", "id")
        )

        return Response({
            "restaurant": RestaurantBrandingSerializer(table.restaurant).data,
            "table": {
                "id": table.id,
                "table_number": table.table_number,
                "static_qr_slug": table.static_qr_slug,
            },
            "menu": CategoryWithItemsSerializer(categories, many=True).data,
        })


class PublicOrderCreateView(APIView):
    """
    Submits a guest order (Cash at Counter or Online Payment).
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PublicOrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = serializer.save()
        return Response(
            OrderDetailSerializer(order).data,
            status=status.HTTP_201_CREATED,
        )


class PublicOrderStatusView(APIView):
    """
    Live polling endpoint for customer order tracking screen.
    """
    permission_classes = [AllowAny]

    def get(self, request, order_id):
        order = get_object_or_404(
            Order.objects.select_related("restaurant", "table", "payment").prefetch_related(
                "items__menu_item"
            ),
            id=order_id,
        )
        return Response(OrderDetailSerializer(order).data)