from rest_framework import serializers
from restaurant_core.models import Category, MenuItem


class MenuItemSerializer(serializers.ModelSerializer):
    """
    Full serializer for managing menu items and displaying items on the QR menu.
    Enforces tenant isolation so items cannot be attached to another restaurant's category.
    """
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = MenuItem
        fields = [
            "id",
            "category",
            "category_name",
            "name",
            "image",
            "description",
            "price",
            "prep_time_minutes",
            "is_available",
        ]

    def validate_category(self, value):
        request = self.context.get("request")
        if request and request.user and request.user.is_authenticated:
            if value.restaurant_id != request.user.restaurant_id:
                raise serializers.ValidationError(
                    "Invalid category. It does not belong to your restaurant."
                )
        return value


class CategoryWithItemsSerializer(serializers.ModelSerializer):
    """
    Nested serializer grouping menu items under ordered categories
    (e.g., 1 = Light Bites, 2 = Snacks, 3 = Heavy Meals) for the public QR menu.
    """
    items = MenuItemSerializer(many=True, read_only=True)

    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "image",
            "display_order",
            "items",
        ]

    def validate_name(self, value):
        request = self.context.get("request")
        if request and request.user and request.user.is_authenticated:
            qs = Category.objects.filter(
                restaurant=request.user.restaurant,
                name=value.strip(),
                is_deleted=False,
            )
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    "A category with this name already exists in your restaurant."
                )
        return value.strip()


class StockToggleSerializer(serializers.ModelSerializer):
    """
    Restricted serializer used by Waiter / Kitchen Helper, Cashier, or Manager
    to toggle item availability when an ingredient runs out.
    """
    class Meta:
        model = MenuItem
        fields = ["id", "name", "is_available"]
        read_only_fields = ["id", "name"]