AVAILABLE_PERMISSIONS = [
    ("can_handle_counter", "Counter POS & Cash Confirm"),
    ("can_refund_cash", "Cash Refund & Order Adjustment"),
    ("can_toggle_stock", "Kitchen Queue & Stock Toggle"),
    ("can_manage_menu", "Manage Menu & Categories"),
    ("can_manage_tables", "Manage Tables & QR Codes"),
    ("can_view_analytics", "View Sales Analytics"),
    ("can_manage_staff", "Manage Staff & Roles"),
]

DEFAULT_ROLE_PERMISSIONS = {
    "MANAGER": {
        "can_handle_counter": False,
        "can_refund_cash": False,
        "can_toggle_stock": False,
        "can_manage_menu": False,
        "can_manage_tables": False,
        "can_view_analytics": False,
        "can_manage_staff": False,
    },
    "CASHIER": {
        "can_handle_counter": False,
        "can_refund_cash": False,
        "can_toggle_stock": False,
        "can_manage_menu": False,
        "can_manage_tables": False,
        "can_view_analytics": False,
        "can_manage_staff": False,
    },
    "WAITER": {
        "can_handle_counter": False,
        "can_refund_cash": False,
        "can_toggle_stock": False,
        "can_manage_menu": False,
        "can_manage_tables": False,
        "can_view_analytics": False,
        "can_manage_staff": False,
    },
}