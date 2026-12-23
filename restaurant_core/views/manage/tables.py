from django.db import transaction
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from restaurant_core.models import RestaurantSubscription, RestaurantTable
from restaurant_core.permissions import HasTenantPermission
from restaurant_core.serializers.restaurant import RestaurantTableSerializer


class RestaurantTableListCreateView(APIView):
    """
    Lists and creates restaurant tables strictly within the tenant's
    currently active subscription max_tables limit.
    """
    permission_classes = [HasTenantPermission("can_manage_tables")]

    def get(self, request):
        restaurant = request.user.restaurant
        tables = RestaurantTable.objects.filter(restaurant=restaurant).order_by(
            "table_number"
        )
        serializer = RestaurantTableSerializer(tables, many=True)

        subscription = getattr(restaurant, "subscription", None)
        is_active = bool(subscription and subscription.is_currently_active)
        max_tables = subscription.max_tables if is_active else 0

        return Response(
            {
                "tables": serializer.data,
                "subscription": {
                    "plan_name": subscription.plan_name
                    if subscription
                    else "No Active Plan",
                    "max_tables": max_tables,
                    "current_count": tables.count(),
                    "is_active": is_active,
                },
            },
            status=status.HTTP_200_OK,
        )

    @transaction.atomic
    def post(self, request):
        restaurant = request.user.restaurant
        subscription = (
            RestaurantSubscription.objects.select_for_update()
            .filter(restaurant=restaurant)
            .first()
        )

        if not subscription or not subscription.is_currently_active:
            return Response(
                {
                    "code": "SUBSCRIPTION_INACTIVE",
                    "detail": (
                        "Your restaurant subscription is inactive or expired. "
                        "Please contact the Super Admin."
                    ),
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        current_count = RestaurantTable.objects.filter(restaurant=restaurant).count()

        if current_count >= subscription.max_tables:
            return Response(
                {
                    "code": "TABLE_LIMIT_REACHED",
                    "detail": (
                        f"You have reached your subscription limit of {subscription.max_tables} tables. "
                        "Please contact the Super Admin to upgrade your plan and add more tables."
                    ),
                    "current_count": current_count,
                    "max_tables": subscription.max_tables,
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = RestaurantTableSerializer(
            data=request.data,
            context={"request": request},
        )
        if serializer.is_valid():
            serializer.save(restaurant=restaurant)
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)