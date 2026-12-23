from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from restaurant_core.models import MenuItem, Order, User
from restaurant_core.permissions import (
    CanToggleStockOrKitchenReady,
    IsSameRestaurantObject,
)
from restaurant_core.serializers import OrderDetailSerializer, StockToggleSerializer


class KitchenActiveQueueView(APIView):
    """
    Ultra-restricted queue view for Kitchen Helper / Waiter mobile screen.
    Shows active IN_PROCESS orders so staff can fire 'Order Ready' from the kitchen.
    """
    permission_classes = [CanToggleStockOrKitchenReady]

    def get(self, request):
        queryset = Order.objects.filter(
            status=Order.Status.IN_PROCESS
        ).select_related("table", "restaurant").prefetch_related("items__menu_item")

        if request.user.role != User.Role.SUPER_ADMIN:
            queryset = queryset.filter(restaurant=request.user.restaurant)

        queryset = queryset.order_by("created_at")
        return Response(OrderDetailSerializer(queryset, many=True).data)


class MarkOrderKitchenReadyView(APIView):
    """
    Fired by Kitchen Helper / Waiter or Cashier when food preparation is complete.
    - Self-service restaurants notify the customer to collect from the counter.
    - Waiter-service restaurants keep surprise delivery UX while alerting the counter.
    """
    permission_classes = [CanToggleStockOrKitchenReady, IsSameRestaurantObject]

    def post(self, request, order_id):
        order = get_object_or_404(
            Order.objects.select_related("restaurant", "table"),
            id=order_id,
        )
        self.check_object_permissions(request, order)

        if order.status != Order.Status.IN_PROCESS:
            return Response(
                {"detail": "Only orders currently in process can be marked as ready."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        order.status = Order.Status.READY_FOR_PICKUP
        order.save(update_fields=["status"])

        return Response(OrderDetailSerializer(order).data)


class ToggleMenuItemStockView(APIView):
    """
    Allows Waiter / Kitchen Helper, Cashier, Manager, or Admin to toggle
    menu item availability when ingredients run out.
    """
    permission_classes = [CanToggleStockOrKitchenReady, IsSameRestaurantObject]

    def patch(self, request, item_id):
        menu_item = get_object_or_404(MenuItem, id=item_id)
        self.check_object_permissions(request, menu_item)

        if "is_available" in request.data:
            serializer = StockToggleSerializer(
                menu_item,
                data={"is_available": request.data["is_available"]},
                partial=True,
            )
            serializer.is_valid(raise_exception=True)
            serializer.save()
        else:
            menu_item.is_available = not menu_item.is_available
            menu_item.save(update_fields=["is_available"])
            serializer = StockToggleSerializer(menu_item)

        return Response(serializer.data)