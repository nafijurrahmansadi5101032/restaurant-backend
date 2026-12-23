from rest_framework.permissions import BasePermission
from restaurant_core.models import User


class IsSuperAdminOnly(BasePermission):
    """
    Allows access strictly to platform Super Admin for tenant onboarding
    and subscription/table-limit management only.
    """
    message = "Only a platform Super Admin can perform this action."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role == User.Role.SUPER_ADMIN
        )


class IsTenantActiveStaff(BasePermission):
    """
    Verifies that the user is an authenticated, active staff member
    assigned to an active restaurant. Explicitly blocks platform Super Admin
    to enforce strict multi-tenant data privacy.
    """
    message = "You must be an active staff member assigned to a restaurant."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated or not user.is_active:
            return False
        if user.role == User.Role.SUPER_ADMIN:
            return False
        return user.restaurant is not None and user.restaurant.is_active


def HasTenantPermission(perm_key: str):
    """
    Dynamic permission factory. Checks the user's JSON permissions field
    configured by the Restaurant Admin.
    """
    class _DynamicPermission(IsTenantActiveStaff):
        message = f"You do not have permission: {perm_key}"

        def has_permission(self, request, view):
            if not super().has_permission(request, view):
                return False
            if request.user.role == User.Role.RESTAURANT_ADMIN:
                return True
            return bool((request.user.permissions or {}).get(perm_key, False))

    return _DynamicPermission


class IsRestaurantAdmin(IsTenantActiveStaff):
    """
    Allows access only to Restaurant Admin for restaurant settings,
    table management, staff management, and full tenant control.
    """
    message = "Only a Restaurant Admin can perform this action."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.user.role == User.Role.RESTAURANT_ADMIN


class IsCounterStaffOrAdmin(IsTenantActiveStaff):
    """
    Now enforces dynamic permissions: Restaurant Admin always passes;
    other staff must have 'can_handle_counter' enabled.
    """
    message = "You do not have permission to access counter and financial operations."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if request.user.role == User.Role.RESTAURANT_ADMIN:
            return True
        return bool((request.user.permissions or {}).get("can_handle_counter", False))


class CanToggleStockOrKitchenReady(IsTenantActiveStaff):
    """
    Now enforces dynamic permissions: Restaurant Admin always passes;
    other staff must have 'can_toggle_stock' enabled.
    """
    message = "You do not have permission to update kitchen or item availability status."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if request.user.role == User.Role.RESTAURANT_ADMIN:
            return True
        return bool((request.user.permissions or {}).get("can_toggle_stock", False))


class IsSameRestaurantObject(BasePermission):
    """
    Object-level permission ensuring staff members can only access or modify
    records belonging to their assigned restaurant. Blocks Super Admin.
    """
    message = "You cannot access or modify data belonging to another restaurant."

    def has_object_permission(self, request, view, obj):
        user = request.user
        if not user or not user.is_authenticated or user.role == User.Role.SUPER_ADMIN:
            return False

        obj_restaurant = getattr(obj, "restaurant", None)
        if obj_restaurant is None and hasattr(obj, "order"):
            obj_restaurant = obj.order.restaurant

        return obj_restaurant == user.restaurant