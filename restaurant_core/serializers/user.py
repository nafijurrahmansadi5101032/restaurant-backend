from rest_framework import serializers
from restaurant_core.models import User
from restaurant_core.permissions.keys import AVAILABLE_PERMISSIONS
from .restaurant import RestaurantBrandingSerializer


class StaffProfileSerializer(serializers.ModelSerializer):
    """
    Returns logged-in staff details along with their restaurant branding
    and normalized dynamic permissions.
    """
    restaurant = RestaurantBrandingSerializer(read_only=True)
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "role",
            "is_active",
            "permissions",
            "restaurant",
        ]
        read_only_fields = ["id", "role", "permissions", "restaurant"]

    def get_permissions(self, obj):
        if obj.role == User.Role.RESTAURANT_ADMIN:
            return {key: True for key, _ in AVAILABLE_PERMISSIONS}
        raw_perms = obj.permissions if isinstance(obj.permissions, dict) else {}
        return {key: bool(raw_perms.get(key, False)) for key, _ in AVAILABLE_PERMISSIONS}


class StaffCreateSerializer(serializers.ModelSerializer):
    """
    Used by Restaurant Admin to create Manager, Cashier, or Waiter accounts
    within their own restaurant tenant.
    """
    password = serializers.CharField(write_only=True, min_length=6)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "password",
            "role",
            "is_active",
        ]

    def validate_role(self, value):
        if value == User.Role.SUPER_ADMIN:
            raise serializers.ValidationError("Cannot assign Super Admin role.")
        return value

    def create(self, validated_data):
        password = validated_data.pop("password")
        perms = {key: False for key, _ in AVAILABLE_PERMISSIONS}
        user = User(**validated_data, permissions=perms)
        user.set_password(password)
        user.save()
        return user