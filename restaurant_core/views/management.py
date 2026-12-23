from django.db import transaction
from django.db.models import Max, Prefetch
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from restaurant_core.models import Category, MenuItem, RestaurantTable
from restaurant_core.permissions import (
    HasTenantPermission,
    IsSameRestaurantObject,
    IsTenantActiveStaff,
)
from restaurant_core.serializers import (
    CategoryWithItemsSerializer,
    MenuItemSerializer,
    RestaurantBrandingSerializer,
    RestaurantTableSerializer,
    StaffProfileSerializer,
)


class CurrentStaffProfileView(APIView):
    """
    Returns the authenticated staff user's role, profile, and restaurant branding.
    """
    permission_classes = [IsTenantActiveStaff]

    def get(self, request):
        return Response(StaffProfileSerializer(request.user).data)


class RestaurantBrandingUpdateView(APIView):
    """
    Allows Restaurant Admin or authorized Manager to view and update
    their own restaurant's logo, cover banner, name, and address.
    """
    permission_classes = [HasTenantPermission("can_manage_menu")]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        restaurant = request.user.restaurant
        return Response(RestaurantBrandingSerializer(restaurant).data)

    def patch(self, request):
        restaurant = request.user.restaurant
        serializer = RestaurantBrandingSerializer(
            restaurant,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class CategoryListCreateView(APIView):
    """
    Lists ordered active (non-deleted) menu categories or creates a new category
    with an auto-incremented sequential display_order.
    """
    permission_classes = [HasTenantPermission("can_manage_menu")]

    def get(self, request):
        active_items_qs = MenuItem.objects.filter(is_deleted=False).order_by(
            "display_order", "id"
        )
        queryset = (
            Category.objects.filter(
                restaurant=request.user.restaurant,
                is_deleted=False,
            )
            .prefetch_related(Prefetch("items", queryset=active_items_qs))
            .order_by("display_order", "id")
        )
        return Response(CategoryWithItemsSerializer(queryset, many=True).data)

    def post(self, request):
        serializer = CategoryWithItemsSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)

        max_order = (
            Category.objects.filter(
                restaurant=request.user.restaurant,
                is_deleted=False,
            ).aggregate(max_val=Max("display_order"))["max_val"]
            or 0
        )
        category = serializer.save(
            restaurant=request.user.restaurant,
            display_order=max_order + 1,
        )
        return Response(
            CategoryWithItemsSerializer(category).data,
            status=status.HTTP_201_CREATED,
        )


class CategoryReorderView(APIView):
    """
    Updates display_order sequentially (1, 2, 3...) based on ordered_ids.
    """
    permission_classes = [HasTenantPermission("can_manage_menu")]

    def post(self, request):
        ordered_ids = request.data.get("ordered_ids")
        if not isinstance(ordered_ids, list) or not ordered_ids:
            return Response(
                {"detail": "ordered_ids must be a non-empty list."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        categories_map = {
            cat.id: cat
            for cat in Category.objects.filter(
                restaurant=request.user.restaurant,
                is_deleted=False,
                id__in=ordered_ids,
            )
        }

        with transaction.atomic():
            to_update = []
            for idx, cat_id in enumerate(ordered_ids, start=1):
                cat = categories_map.get(cat_id)
                if cat and cat.display_order != idx:
                    cat.display_order = idx
                    to_update.append(cat)
            if to_update:
                Category.objects.bulk_update(to_update, ["display_order"])

        return Response({"detail": "Categories reordered successfully."})


class CategoryDetailView(APIView):
    """
    Retrieves, updates, or soft-deletes a specific menu category.
    Preserves historical OrderItem records for Sales Analytics.
    """
    permission_classes = [
        HasTenantPermission("can_manage_menu"),
        IsSameRestaurantObject,
    ]

    def get_object(self, request, pk):
        category = get_object_or_404(
            Category,
            pk=pk,
            restaurant=request.user.restaurant,
            is_deleted=False,
        )
        self.check_object_permissions(request, category)
        return category

    def get(self, request, pk):
        category = self.get_object(request, pk)
        return Response(CategoryWithItemsSerializer(category).data)

    def patch(self, request, pk):
        category = self.get_object(request, pk)
        serializer = CategoryWithItemsSerializer(
            category,
            data=request.data,
            partial=True,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        category = self.get_object(request, pk)
        category.is_deleted = True
        category.save(update_fields=["is_deleted"])
        # Archive all dishes inside this category so they disappear from menus
        category.items.update(is_deleted=True, is_available=False)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MenuItemListCreateView(APIView):
    """
    Lists active (non-deleted) menu items ordered by display_order or creates a new menu item.
    """
    permission_classes = [HasTenantPermission("can_manage_menu")]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        queryset = MenuItem.objects.filter(
            restaurant=request.user.restaurant,
            is_deleted=False,
        ).order_by("display_order", "id")
        return Response(MenuItemSerializer(queryset, many=True).data)

    def post(self, request):
        serializer = MenuItemSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)

        max_order = (
            MenuItem.objects.filter(
                restaurant=request.user.restaurant,
                is_deleted=False,
            ).aggregate(max_val=Max("display_order"))["max_val"]
            or 0
        )
        item = serializer.save(
            restaurant=request.user.restaurant,
            display_order=max_order + 1,
        )
        return Response(MenuItemSerializer(item).data, status=status.HTTP_201_CREATED)


class MenuItemReorderView(APIView):
    """
    Updates MenuItem display_order sequentially (1, 2, 3...) based on ordered_ids.
    """
    permission_classes = [HasTenantPermission("can_manage_menu")]

    def post(self, request):
        ordered_ids = request.data.get("ordered_ids")
        if not isinstance(ordered_ids, list) or not ordered_ids:
            return Response(
                {"detail": "ordered_ids must be a non-empty list."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        items_map = {
            item.id: item
            for item in MenuItem.objects.filter(
                restaurant=request.user.restaurant,
                is_deleted=False,
                id__in=ordered_ids,
            )
        }

        with transaction.atomic():
            to_update = []
            for idx, item_id in enumerate(ordered_ids, start=1):
                item = items_map.get(item_id)
                if item and item.display_order != idx:
                    item.display_order = idx
                    to_update.append(item)
            if to_update:
                MenuItem.objects.bulk_update(to_update, ["display_order"])

        return Response({"detail": "Menu items reordered successfully."})


class MenuItemDetailView(APIView):
    """
    Retrieves, updates, or soft-deletes a specific menu item.
    Preserves historical OrderItem records for Sales Analytics.
    """
    permission_classes = [
        HasTenantPermission("can_manage_menu"),
        IsSameRestaurantObject,
    ]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_object(self, request, pk):
        item = get_object_or_404(
            MenuItem,
            pk=pk,
            restaurant=request.user.restaurant,
            is_deleted=False,
        )
        self.check_object_permissions(request, item)
        return item

    def get(self, request, pk):
        item = self.get_object(request, pk)
        return Response(MenuItemSerializer(item).data)

    def patch(self, request, pk):
        item = self.get_object(request, pk)
        serializer = MenuItemSerializer(
            item,
            data=request.data,
            partial=True,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        item = self.get_object(request, pk)
        item.is_deleted = True
        item.is_available = False
        item.save(update_fields=["is_deleted", "is_available"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class TableDetailView(APIView):
    """
    Retrieves, updates, or deletes a specific restaurant table.
    """
    permission_classes = [
        HasTenantPermission("can_manage_tables"),
        IsSameRestaurantObject,
    ]

    def get_object(self, request, pk):
        table = get_object_or_404(
            RestaurantTable,
            pk=pk,
            restaurant=request.user.restaurant,
        )
        self.check_object_permissions(request, table)
        return table

    def get(self, request, pk):
        table = self.get_object(request, pk)
        return Response(RestaurantTableSerializer(table).data)

    def patch(self, request, pk):
        table = self.get_object(request, pk)
        serializer = RestaurantTableSerializer(
            table,
            data=request.data,
            partial=True,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        table = self.get_object(request, pk)
        table.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)