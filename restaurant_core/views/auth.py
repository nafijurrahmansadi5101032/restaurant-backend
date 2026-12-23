from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from restaurant_core.models import User
from restaurant_core.permissions import IsTenantActiveStaff
from restaurant_core.serializers import StaffProfileSerializer


class StaffLoginView(APIView):
    """
    Authenticates restaurant staff credentials and returns an auth token
    alongside user role, dynamic permissions, and restaurant branding details.
    Blocks Super Admin from logging into the tenant restaurant dashboard.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        username = request.data.get("username", "").strip()
        password = request.data.get("password", "")

        user = authenticate(request, username=username, password=password)
        if not user:
            return Response(
                {"detail": "Invalid username or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.is_active:
            return Response(
                {"detail": "This staff account is inactive."},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Strict SaaS isolation: Super Admin uses Django /admin/ only
        if user.role == User.Role.SUPER_ADMIN:
            return Response(
                {"detail": "Super Admin cannot log into a restaurant dashboard. Use the SaaS Admin panel."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not user.restaurant or not user.restaurant.is_active:
            return Response(
                {"detail": "Your restaurant account is inactive or suspended."},
                status=status.HTTP_403_FORBIDDEN,
            )

        token, _ = Token.objects.get_or_create(user=user)
        user_data = StaffProfileSerializer(user).data

        # Ensure dynamic permissions are always included in the login response
        if user.role == User.Role.RESTAURANT_ADMIN:
            user_data["permissions"] = {
                "can_handle_counter": True,
                "can_refund_cash": True,
                "can_toggle_stock": True,
                "can_manage_menu": True,
                "can_manage_tables": True,
                "can_view_analytics": True,
                "can_manage_staff": True,
            }
        else:
            user_data["permissions"] = user.permissions or {}

        return Response({
            "token": token.key,
            "user": user_data,
        })


class StaffLogoutView(APIView):
    """
    Deletes the current staff member's auth token on logout.
    """
    permission_classes = [IsTenantActiveStaff]

    def post(self, request):
        if request.auth:
            request.auth.delete()
        return Response({"detail": "Successfully logged out."}, status=status.HTTP_200_OK)