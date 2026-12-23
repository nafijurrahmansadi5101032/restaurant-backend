from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from restaurant_core.models import User
from restaurant_core.permissions import HasTenantPermission
from restaurant_core.serializers.staff import StaffManagementSerializer


class StaffListCreateView(APIView):
    """
    Allows Restaurant Admin or staff with 'can_manage_staff' to list and create
    staff members strictly within their own restaurant.
    """
    permission_classes = [HasTenantPermission("can_manage_staff")]

    def get(self, request):
        staff_qs = User.objects.filter(
            restaurant=request.user.restaurant
        ).order_by("-id")
        serializer = StaffManagementSerializer(staff_qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = StaffManagementSerializer(
            data=request.data,
            context={"request": request},
        )
        if serializer.is_valid():
            if (
                serializer.validated_data.get("role") == User.Role.RESTAURANT_ADMIN
                and request.user.role != User.Role.RESTAURANT_ADMIN
            ):
                return Response(
                    {"detail": "Only a Restaurant Admin can create another Restaurant Admin."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if (
                "permissions" in serializer.validated_data
                and request.user.role != User.Role.RESTAURANT_ADMIN
            ):
                return Response(
                    {"detail": "Only a Restaurant Admin can assign custom permissions."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            serializer.save(restaurant=request.user.restaurant)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class StaffDetailView(APIView):
    """
    Allows Restaurant Admin or staff with 'can_manage_staff' to retrieve, update,
    or remove a staff member belonging strictly to their own restaurant.
    """
    permission_classes = [HasTenantPermission("can_manage_staff")]

    def get_object(self, request, pk):
        return get_object_or_404(
            User,
            pk=pk,
            restaurant=request.user.restaurant,
        )

    def get(self, request, pk):
        staff_member = self.get_object(request, pk)
        return Response(StaffManagementSerializer(staff_member).data)

    def patch(self, request, pk):
        staff_member = self.get_object(request, pk)
        is_admin = request.user.role == User.Role.RESTAURANT_ADMIN

        if staff_member.role == User.Role.RESTAURANT_ADMIN and not is_admin:
            return Response(
                {"detail": "Only a Restaurant Admin can modify a Restaurant Admin account."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = StaffManagementSerializer(
            staff_member,
            data=request.data,
            partial=True,
            context={"request": request},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        # Prevent privilege escalation: non-admins cannot grant RESTAURANT_ADMIN role
        if (
            serializer.validated_data.get("role") == User.Role.RESTAURANT_ADMIN
            and not is_admin
        ):
            return Response(
                {"detail": "Only a Restaurant Admin can assign the Restaurant Admin role."},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Prevent self-modification of role/permissions by non-admins
        if staff_member.id == request.user.id and not is_admin:
            if "role" in serializer.validated_data or "permissions" in serializer.validated_data:
                return Response(
                    {"detail": "You cannot modify your own role or permissions."},
                    status=status.HTTP_403_FORBIDDEN,
                )

        # Only Restaurant Admins can modify permission flags
        if "permissions" in serializer.validated_data and not is_admin:
            return Response(
                {"detail": "Only a Restaurant Admin can modify permissions."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        staff_member = self.get_object(request, pk)
        if staff_member.id == request.user.id:
            return Response(
                {"detail": "You cannot delete your own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if (
            staff_member.role == User.Role.RESTAURANT_ADMIN
            and request.user.role != User.Role.RESTAURANT_ADMIN
        ):
            return Response(
                {"detail": "Only a Restaurant Admin can delete a Restaurant Admin account."},
                status=status.HTTP_403_FORBIDDEN,
            )
        staff_member.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)