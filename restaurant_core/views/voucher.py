from decimal import Decimal
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from restaurant_core.models import RestaurantTable, Voucher
from restaurant_core.permissions import HasTenantPermission, IsSameRestaurantObject
from restaurant_core.serializers import PublicVoucherValidateSerializer, VoucherSerializer


class PublicVoucherValidateView(APIView):
    """
    Validates a promo/voucher code from the guest QR checkout modal.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PublicVoucherValidateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        qr_slug = serializer.validated_data["qr_slug"]
        code = serializer.validated_data["code"].strip().upper()
        subtotal = serializer.validated_data["subtotal"]

        table = get_object_or_404(
            RestaurantTable.objects.select_related("restaurant"),
            static_qr_slug=qr_slug,
            restaurant__is_active=True,
        )

        voucher = Voucher.objects.filter(
            restaurant=table.restaurant,
            code=code,
        ).first()

        if not voucher or not voucher.is_valid_now:
            return Response(
                {"detail": "Invalid or expired voucher code."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if subtotal < voucher.min_order_amount:
            return Response(
                {
                    "detail": (
                        f"Minimum order amount of ৳ {voucher.min_order_amount:.0f} "
                        "is required for this voucher."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        discount_amount = voucher.calculate_discount(subtotal)
        final_total = max(Decimal("0.00"), subtotal - discount_amount)

        return Response(
            {
                "code": voucher.code,
                "discount_type": voucher.discount_type,
                "discount_value": str(voucher.discount_value),
                "discount_amount": str(discount_amount),
                "final_total": str(final_total),
            },
            status=status.HTTP_200_OK,
        )


class VoucherListCreateView(APIView):
    """
    Lists or creates vouchers for the authenticated restaurant.
    """
    permission_classes = [HasTenantPermission("can_manage_menu")]

    def get(self, request):
        queryset = Voucher.objects.filter(restaurant=request.user.restaurant)
        return Response(VoucherSerializer(queryset, many=True).data)

    def post(self, request):
        serializer = VoucherSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        code = serializer.validated_data["code"]
        if Voucher.objects.filter(restaurant=request.user.restaurant, code=code).exists():
            return Response(
                {"code": ["A voucher with this code already exists for your restaurant."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        voucher = serializer.save(restaurant=request.user.restaurant)
        return Response(VoucherSerializer(voucher).data, status=status.HTTP_201_CREATED)


class VoucherDetailView(APIView):
    """
    Retrieves, updates, or deletes a specific voucher.
    """
    permission_classes = [
        HasTenantPermission("can_manage_menu"),
        IsSameRestaurantObject,
    ]

    def get_object(self, request, pk):
        voucher = get_object_or_404(
            Voucher,
            pk=pk,
            restaurant=request.user.restaurant,
        )
        self.check_object_permissions(request, voucher)
        return voucher

    def get(self, request, pk):
        voucher = self.get_object(request, pk)
        return Response(VoucherSerializer(voucher).data)

    def patch(self, request, pk):
        voucher = self.get_object(request, pk)
        serializer = VoucherSerializer(voucher, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        new_code = serializer.validated_data.get("code")
        if (
            new_code
            and Voucher.objects.filter(restaurant=request.user.restaurant, code=new_code)
            .exclude(pk=voucher.pk)
            .exists()
        ):
            return Response(
                {"code": ["A voucher with this code already exists for your restaurant."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        voucher = self.get_object(request, pk)
        voucher.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)