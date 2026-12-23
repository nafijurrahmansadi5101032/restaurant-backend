from django import forms
from django.contrib import admin
from unfold.admin import ModelAdmin, StackedInline, TabularInline

from .models import (
    Category,
    MenuItem,
    Order,
    OrderItem,
    Payment,
    Restaurant,
    RestaurantSubscription,
    RestaurantTable,
    User,
    Voucher,
)


class BlockTenantDataAdmin(ModelAdmin):
    """
    Hides and blocks tenant operational data (tables, menu, orders, payments, vouchers)
    from the platform Super Admin in Django Admin for strict SaaS privacy.
    """
    def has_module_permission(self, request):
        return False

    def has_view_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class RestaurantSubscriptionInline(StackedInline):
    model = RestaurantSubscription
    extra = 1
    max_num = 1
    can_delete = False
    fields = ("plan_name", "max_tables", "price", "expires_at")


class RestaurantAdminUserInlineForm(forms.ModelForm):
    new_password = forms.CharField(
        label="Password (set/reset)",
        required=False,
        widget=forms.PasswordInput(render_value=False),
        help_text="Required when creating a new Restaurant Admin. Leave blank when editing to keep current password.",
    )

    class Meta:
        model = User
        fields = ("username", "email", "is_active", "new_password")

    def clean_new_password(self):
        password = self.cleaned_data.get("new_password")
        if not self.instance.pk and not password:
            raise forms.ValidationError("Password is required when creating a new Restaurant Admin.")
        return password


class RestaurantAdminUserInline(TabularInline):
    model = User
    form = RestaurantAdminUserInlineForm
    extra = 1
    fields = ("username", "email", "is_active", "new_password")

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        # Only show Restaurant Admins in the Super Admin inline
        return qs.filter(role=User.Role.RESTAURANT_ADMIN)


@admin.register(Restaurant)
class RestaurantAdmin(ModelAdmin):
    list_display = (
        "name",
        "get_plan",
        "get_max_tables",
        "is_self_service",
        "bkash_enabled",
        "is_active",
        "created_at",
    )
    list_filter = ("is_self_service", "bkash_enabled", "is_active")
    search_fields = ("name", "address")
    exclude = ("logo", "banner")
    fieldsets = (
        (
            "Restaurant Info",
            {
                "fields": ("name", "address", "is_self_service", "is_active"),
            },
        ),
        (
            "bKash Merchant Settings (Optional)",
            {
                "fields": (
                    "bkash_enabled",
                    "bkash_is_sandbox",
                    "bkash_app_key",
                    "bkash_app_secret",
                    "bkash_username",
                    "bkash_password",
                ),
            },
        ),
    )
    inlines = [RestaurantSubscriptionInline, RestaurantAdminUserInline]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("subscription")

    @admin.display(description="Plan")
    def get_plan(self, obj):
        sub = getattr(obj, "subscription", None)
        return sub.plan_name if sub else "—"

    @admin.display(description="Max Tables")
    def get_max_tables(self, obj):
        sub = getattr(obj, "subscription", None)
        return sub.max_tables if sub else "—"

    def save_formset(self, request, form, formset, change):
        instances = formset.save(commit=False)
        for obj in formset.deleted_objects:
            obj.delete()

        for instance in instances:
            if isinstance(instance, User):
                # Always enforce RESTAURANT_ADMIN role for users managed here
                instance.role = User.Role.RESTAURANT_ADMIN
                raw_password = None
                for f in formset.forms:
                    if f.instance == instance:
                        raw_password = f.cleaned_data.get("new_password")
                        break
                if raw_password:
                    instance.set_password(raw_password)
            instance.save()
        formset.save_m2m()

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # Keep subscription.is_active synced with the single Restaurant.is_active toggle
        restaurant = form.instance
        if hasattr(restaurant, "subscription"):
            restaurant.subscription.is_active = restaurant.is_active
            restaurant.subscription.save(update_fields=["is_active"])


# Hide Subscription & User from sidebar since they are managed inside RestaurantAdmin
@admin.register(RestaurantSubscription)
class RestaurantSubscriptionAdmin(BlockTenantDataAdmin):
    pass


@admin.register(User)
class UserAdmin(BlockTenantDataAdmin):
    pass


# --- Tenant Operational Models (Blocked from Super Admin) ---

@admin.register(RestaurantTable)
class RestaurantTableAdmin(BlockTenantDataAdmin):
    list_display = ("table_number", "restaurant", "live_status", "static_qr_slug", "status_updated_at")
    list_filter = ("restaurant", "live_status")
    search_fields = ("table_number", "static_qr_slug")
    readonly_fields = ("static_qr_slug", "status_updated_at")


@admin.register(Category)
class CategoryAdmin(BlockTenantDataAdmin):
    list_display = ("name", "restaurant", "display_order")
    list_filter = ("restaurant",)
    search_fields = ("name",)
    ordering = ("restaurant", "display_order", "id")


@admin.register(MenuItem)
class MenuItemAdmin(BlockTenantDataAdmin):
    list_display = ("name", "restaurant", "category", "price", "prep_time_minutes", "is_available")
    list_filter = ("restaurant", "category", "is_available")
    search_fields = ("name", "description")
    list_editable = ("is_available", "price")


class OrderItemInline(TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("unit_price",)


@admin.register(Order)
class OrderAdmin(BlockTenantDataAdmin):
    list_display = ("order_token", "restaurant", "table", "status", "voucher_code", "discount_amount", "kot_printed", "created_at")
    list_filter = ("restaurant", "status", "kot_printed")
    search_fields = ("order_token", "table__table_number", "voucher_code")
    readonly_fields = ("created_at",)
    inlines = [OrderItemInline]


@admin.register(Payment)
class PaymentAdmin(BlockTenantDataAdmin):
    list_display = ("order", "payment_method", "payment_status", "total_amount", "paid_amount", "cash_refunded_amount", "handled_by", "paid_at")
    list_filter = ("payment_status", "payment_method", "order__restaurant")
    search_fields = ("order__order_token", "gateway_txn_id")
    readonly_fields = ("paid_at",)


@admin.register(Voucher)
class VoucherAdmin(BlockTenantDataAdmin):
    list_display = ("code", "restaurant", "discount_type", "discount_value", "used_count", "max_uses", "is_active")
    list_filter = ("restaurant", "discount_type", "is_active")
    search_fields = ("code",)