from django.urls import path

from restaurant_core.views import (
    AdjustOrderAndRefundView,
    CallOrderPickupView,
    CategoryDetailView,
    CategoryListCreateView,
    CategoryReorderView,
    ConfirmCashPaymentView,
    CounterOrderListView,
    CounterTableGridView,
    CounterUpdateTableStatusView,
    CurrentStaffProfileView,
    KitchenActiveQueueView,
    MarkKotPrintedView,
    MarkOrderKitchenReadyView,
    MarkOrderServedView,
    MenuItemDetailView,
    MenuItemListCreateView,
    MenuItemReorderView,
    PublicOrderCreateView,
    PublicOrderStatusView,
    PublicTableMenuView,
    PublicVoucherValidateView,
    RestaurantBrandingUpdateView,
    RestaurantTableListCreateView,
    SalesAnalyticsDashboardView,
    StaffDetailView,
    StaffListCreateView,
    StaffLoginView,
    StaffLogoutView,
    TableDetailView,
    ToggleMenuItemStockView,
    VoucherDetailView,
    VoucherListCreateView,
)
from restaurant_core.views.bkash import (
    BkashCallbackView,
    BkashCreatePaymentView,
    RestaurantPaymentSettingsView,
)

urlpatterns = [
    path("auth/login/", StaffLoginView.as_view(), name="staff-login"),
    path("auth/logout/", StaffLogoutView.as_view(), name="staff-logout"),

    # Guest QR Endpoints
    path("public/menu/<str:qr_slug>/", PublicTableMenuView.as_view(), name="public-table-menu"),
    path("public/vouchers/validate/", PublicVoucherValidateView.as_view(), name="public-voucher-validate"),
    path("public/orders/", PublicOrderCreateView.as_view(), name="public-order-create"),
    path("public/orders/<int:order_id>/", PublicOrderStatusView.as_view(), name="public-order-status"),

    # bKash Sandbox Payment Endpoints
    path("public/payments/bkash/create/", BkashCreatePaymentView.as_view(), name="bkash-create-payment"),
    path("public/payments/bkash/callback/", BkashCallbackView.as_view(), name="bkash-callback"),

    # Staff Profile
    path("staff/me/", CurrentStaffProfileView.as_view(), name="staff-profile"),

    # Kitchen Helper & Waiter Endpoints
    path("kitchen/queue/", KitchenActiveQueueView.as_view(), name="kitchen-active-queue"),
    path("kitchen/orders/<int:order_id>/ready/", MarkOrderKitchenReadyView.as_view(), name="kitchen-order-ready"),
    path("kitchen/menu-items/<int:item_id>/toggle-stock/", ToggleMenuItemStockView.as_view(), name="kitchen-toggle-stock"),

    # Counter, Billing & Table CCTV Endpoints
    path("counter/tables/", CounterTableGridView.as_view(), name="counter-table-grid"),
    path("counter/tables/<int:table_id>/status/", CounterUpdateTableStatusView.as_view(), name="counter-table-status"),
    path("counter/orders/", CounterOrderListView.as_view(), name="counter-order-list"),
    path("counter/orders/<int:order_id>/confirm-cash/", ConfirmCashPaymentView.as_view(), name="counter-confirm-cash"),
    path("counter/orders/<int:order_id>/kot-printed/", MarkKotPrintedView.as_view(), name="counter-kot-printed"),
    path("counter/orders/<int:order_id>/call-pickup/", CallOrderPickupView.as_view(), name="counter-order-call-pickup"),
    path("counter/orders/<int:order_id>/served/", MarkOrderServedView.as_view(), name="counter-order-served"),
    path("counter/orders/<int:order_id>/adjust/", AdjustOrderAndRefundView.as_view(), name="counter-order-adjust"),

    # Live & Date-Wise Sales Analytics
    path("dashboard/sales-analytics/", SalesAnalyticsDashboardView.as_view(), name="sales-analytics"),

    # Tenant Management Endpoints (APIView)
    path("manage/branding/", RestaurantBrandingUpdateView.as_view(), name="manage-branding"),
    path("manage/payment-settings/", RestaurantPaymentSettingsView.as_view(), name="manage-payment-settings"),
    path("manage/staff/", StaffListCreateView.as_view(), name="manage-staff-list"),
    path("manage/staff/<int:pk>/", StaffDetailView.as_view(), name="manage-staff-detail"),
    path("manage/categories/", CategoryListCreateView.as_view(), name="manage-category-list"),
    path("manage/categories/reorder/", CategoryReorderView.as_view(), name="manage-category-reorder"),
    path("manage/categories/<int:pk>/", CategoryDetailView.as_view(), name="manage-category-detail"),
    path("manage/menu-items/", MenuItemListCreateView.as_view(), name="manage-menu-item-list"),
    path("manage/menu-items/reorder/", MenuItemReorderView.as_view(), name="manage-menu-item-reorder"),
    path("manage/menu-items/<int:pk>/", MenuItemDetailView.as_view(), name="manage-menu-item-detail"),
    path("manage/tables/", RestaurantTableListCreateView.as_view(), name="manage-table-list"),
    path("manage/tables/<int:pk>/", TableDetailView.as_view(), name="manage-table-detail"),
    path("manage/vouchers/", VoucherListCreateView.as_view(), name="manage-voucher-list"),
    path("manage/vouchers/<int:pk>/", VoucherDetailView.as_view(), name="manage-voucher-detail"),
]