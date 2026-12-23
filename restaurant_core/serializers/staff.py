from rest_framework import serializers
from restaurant_core.models import User
from restaurant_core.permissions.keys import AVAILABLE_PERMISSIONS

VALID_PERMISSION_KEYS = [key for key, _ in AVAILABLE_PERMISSIONS]


def get_all_false_permissions():
    return {key: False for key in VALID_PERMISSION_KEYS}


class StaffManagementSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, min_length=6)
    permissions = serializers.JSONField(required=False)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "permissions",
            "password",
        ]
        read_only_fields = ["id"]

    def validate_role(self, value):
        allowed_roles = [
            User.Role.RESTAURANT_ADMIN,
            User.Role.MANAGER,
            User.Role.CASHIER,
            User.Role.WAITER,
        ]
        if value not in allowed_roles:
            raise serializers.ValidationError("Invalid role selected.")
        return value

    def validate_permissions(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError(
                "Permissions must be a JSON object mapping permission keys to booleans."
            )

        normalized = get_all_false_permissions()
        for key, val in value.items():
            if key not in VALID_PERMISSION_KEYS:
                raise serializers.ValidationError(f"Unknown permission key: '{key}'.")
            if not isinstance(val, bool):
                raise serializers.ValidationError(
                    f"Permission '{key}' must be a boolean (true or false)."
                )
            normalized[key] = val

        return normalized

    def create(self, validated_data):
        password = validated_data.pop("password", None)
        perms = validated_data.pop("permissions", None)

        # All permissions default to False (Principle of Least Privilege)
        if perms is None:
            perms = get_all_false_permissions()

        user = User(**validated_data, permissions=perms)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance